#!/usr/bin/env python3
"""Build a private, development-signed CVJ1 image pair offline. Never open a device."""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import shlex
import stat
import struct
import subprocess
import sys
import tempfile
import zlib

# SM-G780G, ZTO, AP G780GXXS3CVJ1. Do not reuse these constants on a sibling model.
STOCK = {
    "boot.img": "10b656bb639ded473c92390f2d878c85d74b316e916a943163970728cd3b344f",
    "dtbo.img": "4917509dbbb6cee94345c205347a0af08f91115ef4556cdf633dd40459ad136d",
    "recovery.img": "376dc72aba782a6f8b5ac72eb30461d8073ceb203fd962b0d51af20130bec21c",
    "vbmeta.img": "932e7c91dcfa2ffe9d52bd27b383f517040529781dc09f2596bb0af7bc24c646",
    "vbmeta_samsung.img": "0d0c9eef6bbbf507b18b6378b7601db8594464a47bf8ccfa653a698ad7abbff2",
}
AOSP = {  # android-15.0.0_r1
    "avbtool.py": "78a50c8620985709f2e131cf948dcd66ecc43f09ed735e09d75751a7e21e4eb8",
    "mkbootimg.py": "37d84b3d162e0bc62e36c1f4e1c63c85ea0caa9f29be023eb2f8efe006ad948c",
    "unpack_bootimg.py": "a9d260978a63bd06a24b6347e7dee8a28ff96639793caea15dff6aa491316308",
    "gki/generate_gki_certificate.py": "6ee0b2e3c3323ae8fccf326bf9a526451eac977005efabf7d129b3063bcfb945",
}
BOOT_SIZE = 67108864
VBMETA_SIZE = 65536
MARKER = b"SEANDROIDENFORCE"
MANDATORY = """ARM64 DEVTMPFS FHANDLE CGROUPS CGROUP_PIDS BLK_DEV_INITRD RD_GZIP
               SCSI_UFS_QCOM EXT4_FS TUN USB_CONFIGFS_ACM USB_DWC3_MSM
               PID_NS USER_NS NET_NS SECCOMP SECCOMP_FILTER NFT_COUNTER
               NFT_CHAIN_NAT_IPV4 NFT_CHAIN_NAT_IPV6 NFT_MASQ_IPV4 NFT_MASQ_IPV6
               CNSS_QCA6390 QCA_CLD_WLAN THERMAL THERMAL_TSENS BATTERY_SAMSUNG_V2
               CHARGER_MAX77705 FUELGAUGE_MAX77705 PSTORE_RAM""".split()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(path, limit, digest=None):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= limit,
            "invalid input type or size")
    with path.open("rb") as f:
        data = f.read(limit + 1)
    require(0 < len(data) <= limit and (not digest or hashlib.sha256(data).hexdigest() == digest),
            "input digest or length mismatch")
    return data


def private(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(info.st_mode) and info.st_uid == os.geteuid() and
            stat.S_IMODE(info.st_mode) == (0o700 if directory else 0o600),
            "check owner and private permissions")


def unpack_gzip(data, limit):
    unpack = zlib.decompressobj(31)
    result = unpack.decompress(data, limit + 1)
    require(len(result) <= limit and unpack.eof, "incomplete or oversized gzip")
    return result, unpack.unused_data


def check_kernel(image, config):
    require(64 < len(image) <= 53477388 and image[56:60] == b"ARMd", "expected a raw ARM64 Image")
    offset, size, flags = struct.unpack_from("<3Q", image, 8)
    require((offset, flags) == (524288, 10) and len(image) <= size <= 73687040,
            "outside the stock Image memory envelope")
    start = image.find(b"IKCFG_ST\x1f\x8b")
    require(start > 0 and b"Linux version 4.19.325-cip136-st20-r8q-debian" in image,
            "unexpected downstream kernel")
    enabled, rest = unpack_gzip(image[start + 8:], 1 << 20)
    require(rest.startswith(b"IKCFG_ED") and enabled == config, "embedded configuration mismatch")
    lines = set(config.splitlines())
    require(all(f"CONFIG_{item}=y".encode() in lines for item in MANDATORY), "missing board support")
    require(not any(s.startswith((b"CONFIG_FW_LOADER_USER_HELPER=",
                                  b"CONFIG_SENSORS_A96T3X6_FORCE_FW_UPDATE=")) for s in lines),
            "unexpected firmware policy")


def check_rescue(data, deployment, operator):
    raw, extra = unpack_gzip(data, 16 << 20)
    require(not extra, "multiple ramdisks")
    # Only the files from rescue.list plus the seven shared libraries.
    folder = Path(__file__).resolve().parents[1] / "kernel"
    names = {row.split()[1].lstrip("/") for row in (folder / "rescue.list").read_text().splitlines()}
    scripts = {"init": "r8q-init", "bin/r8q-root": "r8q-root", "bin/r8q-gadget": "r8q-gadget"}
    names.update("lib/" + so for so in ("ld-linux-aarch64.so.1", "libc.so.6", "libcrypt.so.1",
                 "libtomcrypt.so.1", "libtommath.so.1", "libgmp.so.10", "libz.so.1"))
    cursor = 0
    for _ in range(len(names) + 1):
        h = raw[cursor:cursor + 110]
        require(re.fullmatch(rb"070701[0-9A-Fa-f]{104}", h), "invalid newc header")
        _, mode, uid, gid, _, _, size, _, _, _, _, length, _ = [
            int(h[i:i+8], 16) for i in range(6, 110, 8)]
        cursor += 110
        require(1 < length <= 128 and raw[cursor + length - 1:cursor + length] == b"\0",
                "invalid member")
        name = raw[cursor:cursor + length - 1].decode("ascii")
        cursor = (cursor + length + 3) & ~3
        value = raw[cursor:cursor + size]
        cursor = (cursor + size + 3) & ~3
        if name == "TRAILER!!!":
            require(not names and not size and not any(raw[cursor:]), "invalid archive tail")
            return
        require(name in names and uid == gid == 0 and len(value) == size, "unexpected member or owner")
        names.remove(name)
        if name == "root/.ssh/authorized_keys":
            require(mode == 0o100600 and re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/]{68}\n", value)
                    and operator.count(b"\n") == 1 and operator.endswith(b"\n")
                    and operator.split()[:2] == value.split(),
                    "missing or ambiguous operator key")
        if name in scripts:
            require(mode == (0o100644 if name == "bin/r8q-root" else 0o100755)
                    and value == (folder / scripts[name]).read_bytes(), "unexpected rescue script")
        if name == "etc/r8q-id":
            require(mode == 0o100600 and re.fullmatch(rb"[a-f0-9]{32}\n", value)
                    and value == deployment, "bad deployment ID")
    raise ValueError("missing archive trailer")


def run(*args):
    return subprocess.run([sys.executable, "-B", "-E", "-s", *args], check=True, timeout=75,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def signed_descriptors(api, path, key=None):
    handler = api.ImageHandler(str(path), read_only=True)
    avb = api.Avb()
    _, header, descs, _ = avb._parse_image(handler)
    blob = avb._load_vbmeta_blob(handler)
    require((header.algorithm_type, header.flags, header.rollback_index,
             header.rollback_index_location) == (2, 0, 0, 0)
            and api.verify_vbmeta_signature(header, blob), "AVB signature or policy mismatch")
    if key is not None:
        start = 256 + header.authentication_data_block_size + header.public_key_offset
        require(blob[start:start + header.public_key_size] == key, "wrong development key")
    return descs


def check_descriptors(before, after, boot):
    def split(items):
        target = [d for d in items if getattr(d, "partition_name", "") == "boot"]
        require(len(target) == 1 and target[0].flags == 0, "ambiguous boot descriptor")
        return bytes(target[0].encode()), sorted(bytes(d.encode()) for d in items if d is not target[0])

    old, original = split(before)
    new, preserved = split(after)
    require(len(original) == 18 and original == preserved and new != old
            and split(boot) == (new, []), "unexpected AVB descriptor change")


def build(args, tmp):
    for name, digest in AOSP.items():
        dest = tmp / name
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes(read(args.aosp / name, 1 << 20, digest))
    avb = tmp / "avbtool.py"
    spec = importlib.util.spec_from_file_location("avbtool", avb)
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    for name, digest in STOCK.items():
        read(args.stock / name, 82 << 20, digest)
    stock = args.stock / "boot.img"
    for name in ("boot.img", "dtbo.img", "recovery.img"):
        run(avb, "verify_image", "--image", args.stock / name)
    boot, meta = tmp / "boot.img", tmp / "vbmeta.img"
    original = args.stock / "vbmeta.img"
    base = tmp / "base"
    options = shlex.split(run(tmp / "unpack_bootimg.py", "--boot_img", stock,
                              "--out", base, "--format=mkbootimg").decode())
    run(tmp / "mkbootimg.py", *options, "--output", boot)
    prefix = boot.read_bytes()
    require(len(prefix) == 55877632 and stock.read_bytes().startswith(prefix + MARKER),
            "cannot reproduce original header and payload")
    kernel = read(args.kona / "arch/arm64/boot/Image", 53477388)
    check_kernel(kernel, read(args.kona / ".config", 1 << 20))
    rescue = read(args.rescue, 8 << 20)
    check_rescue(rescue, read(args.rescue.parent / "deployment", 33), read(args.operator, 512))
    (base / "kernel").write_bytes(kernel)
    (base / "ramdisk").write_bytes(rescue)
    cmd = options.index("--cmdline") + 1
    options[cmd] = options[cmd].replace("firmware_class.path=/vendor/firmware_mnt/image",
                                        "firmware_class.path=/lib/firmware")
    options[cmd] += " r8q.target=G780GXXS3CVJ1 rdinit=/init net.ifnames=0 loglevel=7"
    require(len(options[cmd].encode()) < 512, "command line too long")
    run(tmp / "mkbootimg.py", *options, "--output", boot)
    require(boot.stat().st_size <= len(prefix), "payload larger than original boot payload")
    with boot.open("ab") as f:
        f.write(MARKER)
    signing = ["--key", args.key, "--algorithm", "SHA256_RSA4096"]
    run(avb, "add_hash_footer", "--image", boot, "--partition_name", "boot", "--partition_size",
        str(BOOT_SIZE), "--hash_algorithm", "sha256", *signing)
    run(avb, "make_vbmeta_image", "--output", meta, "--padding_size", str(VBMETA_SIZE), *signing,
        "--include_descriptors_from_image", original, "--include_descriptors_from_image", boot)
    run(avb, "verify_image", "--image", boot, "--key", args.key)
    run(avb, "extract_public_key", "--key", args.key, "--output", tmp / "public.avb")
    key = (tmp / "public.avb").read_bytes()
    check_descriptors(signed_descriptors(api, original), signed_descriptors(api, meta, key),
                      signed_descriptors(api, boot, key))
    check = tmp / "roundtrip"
    run(tmp / "unpack_bootimg.py", "--boot_img", boot, "--out", check)
    for name in ("kernel", "ramdisk", "dtb"):
        require((check / name).read_bytes() == (base / name).read_bytes(), "roundtrip mismatch")
    require(boot.stat().st_size == BOOT_SIZE and meta.stat().st_size == VBMETA_SIZE,
            "unexpected output sizes")
    pair = tmp / "pair"
    pair.mkdir()
    with (pair / "SHA256SUMS").open("x") as manifest:
        for item in (boot, meta):
            manifest.write(f"{hashlib.sha256(item.read_bytes()).hexdigest()}  {item.name}\n")
            item.rename(pair / item.name)
    require(not args.output.exists() and not args.output.is_symlink(), "output already exists")
    pair.rename(args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("aosp", "stock", "kona", "rescue", "operator", "key", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        private(args.output.parent, True)
        private(args.key)
        private(args.rescue)
        require(not args.output.exists() and not args.output.is_symlink(), "choose a fresh output")
        with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
            build(args, Path(tmp).absolute())
    except (OSError, ValueError, KeyError, struct.error, zlib.error, subprocess.SubprocessError) as error:
        sys.exit(f"Private build stopped. {error if type(error) is ValueError else type(error).__name__}")
    print("Offline build passed. Physical acceptance and restoration remain untested.")


if __name__ == "__main__":
    main()
