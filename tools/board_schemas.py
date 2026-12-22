#!/usr/bin/env python3
"""Compare the two DTBs against the release and one isolated upstream binding update."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

WORK = Path("/work/board-kernel")
SOURCES = Path("/sources")
VENUS = "/soc@0/video-codec@aa00000"
YAML = "qcom,sm8250-venus.yaml"
BINDING = "http://devicetree.org/schemas/media/" + YAML
ORIGINAL = "e477c7618a1b6f339813864b679d3366fbacba29d57e83c370537123996edbe6"
BOARD = "sm8250-samsung-r8q"


def check_venus(results, phase):
    if not isinstance(results, list):
        raise ValueError("Expected a diagnostic array")
    if phase == "corrected" and not results:
        return
    if phase not in ("baseline", "control"):
        raise ValueError("Unexpected phase or nonempty validation report")
    seen = []
    for result in results:
        if (result["type"], result["level"], result["node"], result["compatible"],
                result["schema"]) != ("validation", "error", VENUS, "qcom,sm8250-venus", BINDING):
            raise ValueError("Unexpected binding or device tree node")
        path = result["property_path"]
        if not path or path[0] not in ("power-domain-names", "power-domains"):
            raise ValueError("Unexpected power property")
        name = path[0]
        if phase == "baseline":
            want = [name], ["properties", name, "maxItems"]
        else:
            want = [name, 3], ["properties", name, "items", 3, "const"]
        if (path, result["schema_path"]) != want:
            raise ValueError("Unexpected schema rule")
        seen.append(name)
    expected = ["power-domain-names", "power-domains"] if phase == "baseline" else ["power-domain-names"]
    if sorted(seen) != expected:
        raise ValueError("Expected diagnostic missing or repeated")


def tool(temp, module, *args):
    launch = f"from dtschema.{module} import main; import sys; sys.exit(main())"
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(temp / "wheel")}
    subprocess.run([sys.executable, "-c", launch, *args], check=True, env=env, cwd=temp)


def inspect(temp, schema, image, phase):
    report = WORK / f"{image.stem}.{phase}.json"
    output = temp / "report.json"
    tool(temp, "dtb_validate", "-s", schema, "--json-output", output, image)
    output.replace(report)
    diagnostics = json.loads(report.read_bytes())
    check_venus(diagnostics, phase)
    print(f"{phase} {image.name} diagnostics={len(diagnostics)}", flush=True)


def audit(temp):
    subprocess.run(["sha256sum", "-c", "--strict", "/repo/lab/dtschema.sha256"], cwd=SOURCES, check=True)
    release = subprocess.check_output(["/repo/tools/kernel-release"], text=True).strip()
    bindings = SOURCES / release / "Documentation/devicetree/bindings"
    with zipfile.ZipFile(SOURCES / "dtschema-2026.12-py3-none-any.whl") as archive:
        archive.extractall(temp / "wheel")
    tool(temp, "mk_schema", "--version")
    images = [WORK / "arch/arm64/boot/dts/qcom" / (BOARD + ".dtb"), WORK / (BOARD + "-headless.dtb")]
    for image in images:
        status = subprocess.check_output(["fdtget", "-t", "s", image, VENUS, "status"], text=True)
        if status.strip() != "disabled":
            raise ValueError("Unexpected video codec state")
    if hashlib.sha256((bindings / "media" / YAML).read_bytes()).hexdigest() != ORIGINAL:
        raise ValueError("Re-review the kernel's SM8250 Venus binding before running this test")
    # Never modify the source checkout. These are complete schema sets with one file changed.
    comparison = temp / "bindings"
    shutil.copytree(bindings, comparison, symlinks=True)
    shutil.copyfile(SOURCES / YAML, comparison / "media" / YAML)
    for phase, source in (("baseline", bindings), ("corrected", comparison)):
        schema = temp / f"{phase}.json"
        tool(temp, "mk_schema", "-j", "-o", schema, source)
        for image in images:
            inspect(temp, schema, image, phase)
    control = temp / "control.dtb"
    shutil.copyfile(images[-1], control)
    subprocess.run(["fdtput", "-t", "s", control, VENUS, "power-domain-names",
                    "venus", "vcodec0", "mx", "invalid-domain"], check=True)
    inspect(temp, temp / "corrected.json", control, "control")


if __name__ == "__main__":
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=WORK) as scratch:
        audit(Path(scratch))
    print("R8Q_BOARD_SCHEMAS_ACCEPTED")
