#!/usr/bin/python3 -I
"""Project selection and tmux sessions shared by SSH and the handset."""
from dataclasses import dataclass
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

ROOT = Path.home() / "work"
PIN = Path.home() / ".config/r8q/pin"
PIN_LENGTH = 6
ACCOUNTS = PIN.with_name("accounts.json")


def projects():
    if not ROOT.is_dir():
        return []
    return sorted((p for p in ROOT.iterdir()
                   if re.fullmatch(r"[\w][\w .-]*", p.name)
                   and not p.is_symlink() and p.is_dir()
                   and not (p / ".git").is_symlink() and (p / ".git").is_dir()),
                  key=lambda p: (p.name.casefold(), p.name))


@dataclass(frozen=True)
class Action:
    key: str
    title: str
    command: tuple
    detail: str


def actions(path):
    items = [
        Action("codex", "Codex OpenAI", ("codex", "--sandbox", "workspace-write",
                                         "--ask-for-approval", "on-request"), "Editar e testar com o Codex"),
        Action("shell", "Terminal", ("bash", "-i"), "Abrir o Bash nesta pasta"),
        Action("git", "Git", ("git", "--no-pager", "status", "-sb"), "Ver branch e alterações"),
        Action("copilot", "GitHub Copilot", ("copilot",), "Abrir o assistente do GitHub"),
    ]
    manifest = path / "package.json"
    try:
        if manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_size <= 1048576:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            script = data.get("scripts", {}).get("dev")
            if isinstance(script, str) and script.strip():
                cmd = ("npm", "run", "dev")
                script = script.strip()
                if script in ("next dev", "vite"):
                    cmd += ("--", "--hostname" if script.startswith("next") else "--host",
                            "127.0.0.1")
                items.append(Action("dev", "npm run dev", cmd, "Iniciar o servidor de desenvolvimento"))
    except (OSError, AttributeError, ValueError, RecursionError):
        pass
    return items


def session(path, action):
    stem = re.sub(r"[^a-zA-Z0-9_-]", "-", path.name)[:32]
    tag = hashlib.sha256(path.name.encode()).hexdigest()[:12]
    return f"p-{stem}-{tag}-{action.key}"


def sessions():
    # Use only the server started in the resource-limited service.
    try:
        result = subprocess.run(["tmux", "-N", "list-sessions", "-F", "#{session_name}"],
                                capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return set(result.stdout.splitlines()) if result.returncode == 0 else set()


def find(name, key):
    for path in projects():
        if path.name == name:
            for action in actions(path):
                if action.key == key:
                    return path, action
    raise ValueError("Projeto ou ação indisponível.")


def attach(path, action):
    target = session(path, action)
    active = sessions()
    if "hub" not in active:
        raise ValueError("Serviço de terminal indisponível. Confira r8q-terminal.")
    if target not in active:
        result = subprocess.run(["tmux", "-N", "new-session", "-d", "-s", target, "-c",
                                 str(path), sys.executable, "-I", str(Path(__file__).resolve()),
                                 "_run", path.name, action.key])
        if result.returncode and target not in sessions():
            raise ValueError("Não foi possível abrir a sessão.")
    mode = "switch-client" if os.environ.get("TMUX") else "attach-session"
    return subprocess.call(["tmux", "-N", mode, "-t", "=" + target])


def account(path, choose=None, *, default="1"):
    if path not in projects():
        raise ValueError("Projeto desconhecido.")
    if ACCOUNTS.is_symlink():
        raise ValueError("Revise o arquivo de contas do Supabase.")
    try:
        if ACCOUNTS.stat().st_size > 1048576 or not ACCOUNTS.is_file():
            raise ValueError("Revise o arquivo de contas do Supabase.")
        config = json.loads(ACCOUNTS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        config = {}
    except (json.JSONDecodeError, UnicodeError, RecursionError) as exc:
        raise ValueError("Revise o arquivo de contas do Supabase.") from exc
    if not isinstance(config, dict) or not all(v in ("1", "2") for v in config.values()):
        raise ValueError("Revise a seleção de contas.")
    if choose is not None:
        if choose not in ("1", "2"):
            raise ValueError("Escolha 1 ou 2.")
        config[path.name] = choose
        ACCOUNTS.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=ACCOUNTS.parent, delete=False) as f:
            f.write(json.dumps(config, sort_keys=True).encode("utf-8"))
        os.replace(f.name, ACCOUNTS)
    return config.get(path.name, default)


def supabase_env(number):
    if number not in ("1", "2"):
        raise ValueError("Escolha a conta 1 ou 2.")
    directory = Path.home() / (".supabase" if number == "1" else ".supabase-2")
    if directory.is_symlink():
        raise ValueError("Verifique a pasta do Supabase.")
    directory.mkdir(mode=0o700, exist_ok=True)
    directory.chmod(0o700)
    env = dict(os.environ, SUPABASE_HOME=str(directory), SUPABASE_NO_KEYRING="1",
               SUPABASE_TELEMETRY_DISABLED="1")
    env.pop("SUPABASE_ACCESS_TOKEN", None)
    return env


def launch(path, action):
    os.chdir(path)
    os.environ.pop("SUPABASE_ACCESS_TOKEN", None)
    os.environ.update(supabase_env(account(path)))
    # Only activate a local Python environment for the user's interactive shell.
    venv = path / ".venv"
    if action.key == "shell":
        if (venv / "bin/python").is_file():
            os.environ["VIRTUAL_ENV"] = str(venv)
            os.environ["PATH"] = str(venv / "bin") + os.pathsep + os.environ["PATH"]
        os.execvp("bash", action.command)
    result = 1
    try:
        result = subprocess.call(action.command)
        if result:
            print(f"Comando encerrado com código {result}.")
    except (OSError, KeyboardInterrupt):
        print("Comando interrompido ou ausente.")
    if action.key == "git" or result != 0:
        print("Digite exit para fechar ou Ctrl-b e d para manter a sessão.")
        os.execlp("bash", "bash", "-i")
    return 0


def derive(pin, salt):
    return hashlib.scrypt(pin.encode("ascii"), salt=salt, n=2**15, r=8, p=1,
                          dklen=32, maxmem=64 * 1024 * 1024)


def valid_pin(pin):
    return bool(re.fullmatch(r"[0-9]{" + str(PIN_LENGTH) + "}", pin))


def save_pin(pin):
    if not valid_pin(pin):
        raise ValueError("Use seis números.")
    salt = secrets.token_bytes(16)
    digest = derive(pin, salt)
    PIN.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=PIN.parent, delete=False) as output:
        output.write(salt + digest)
        output.flush()
        os.fsync(output.fileno())
    os.replace(output.name, PIN)


def check_pin(pin):
    if not valid_pin(pin):
        return False
    try:
        if PIN.is_symlink() or not PIN.is_file() or PIN.stat().st_mode & 0o077:
            return False
        with PIN.open("rb") as f:
            data = f.read(49)
        return len(data) == 48 and hmac.compare_digest(derive(pin, data[:16]), data[16:])
    except OSError:
        return False


def enroll():
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise ValueError("Defina o PIN em um terminal interativo.")
    print("Use um PIN de 6 dígitos só para a tela do S20. A entrada fica oculta.")
    one = getpass.getpass("Novo PIN: ")
    if not valid_pin(one) or one != getpass.getpass("Repita o PIN: "):
        raise ValueError("O PIN precisa de seis números iguais nas duas entradas.")
    save_pin(one)
    print("PIN definido. Toque na tela do S20 para entrar.")


def login(number="1"):
    if not sys.stdin.isatty():
        raise ValueError("Use o terminal interativo para entrar no Supabase.")
    os.chdir(Path.home())
    env = supabase_env(number)
    print(f"Supabase · Conta {number}. Confirme o usuário no navegador.", flush=True)
    code = subprocess.call(["supabase", "login", "--no-browser", "--name",
                            "r8q-debian-" + number], env=env)
    if code:
        return code
    check = subprocess.run(["supabase", "whoami", "--output-format", "json"], env=env,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
    if check.returncode:
        print("A identificação falhou em uma nova sessão. Tente novamente.")
    else:
        print(f"Conta {number} validada em nova sessão.")
    return check.returncode


def menu():
    selected = None
    error = ""
    while True:
        active = sessions()
        width = min(68, max(22, shutil.get_terminal_size().columns - 1))
        color = sys.stdout.isatty() and os.environ.get("TERM", "dumb") != "dumb"
        if color:
            print("\033[2J\033[H", end="")
        heading = "Projetos" if not selected else selected.name
        print(("\033[1;36m" if color else "") + ("S20 FE  /  " + heading)[:width]
              + ("\033[0m" if color else ""))
        print("─" * width)
        entries = actions(selected) if selected else projects()
        running = False
        for i, item in enumerate(entries, 1):
            if selected:
                title, live = item.title, session(selected, item) in active
            else:
                title = item.name
                live = any(session(item, a) in active for a in actions(item))
            running |= live
            label = f"{i:2}  {title}"
            if live:
                label = label[:width-3] + "  ●"
            print(label[:width])
        if not selected:
            print(" p  PIN da tela   s  Supabase")
        else:
            try:
                number = account(selected, default=None)
                label = f"Conta {number}" if number else "Padrão (1)"
                print(f" s  Supabase · {label}")
            except (ValueError, OSError):
                print("    Revise as contas do Supabase.")
        if running:
            print(" ●  Sessão aberta")
        print(" 0  " + ("Voltar" if selected else "Sair para o shell"))
        if selected:
            print("Ctrl-b e d  ·  Voltar sem fechar")
        if error:
            print(error)
            error = ""
        answer = input("› ").strip().lower()
        try:
            if answer in ("0", "q"):
                if selected is None:
                    return 0
                selected = None
            elif not selected and answer == "p":
                enroll()
                input("Enter para voltar ")
            elif answer == "s":
                prompt = "Usar nas próximas sessões" if selected else "Entrar no Supabase"
                number = input(prompt + " · 1 ou 2 (0 volta) › ").strip()
                if number != "0":
                    if selected:
                        account(selected, number)
                        error = "Sessões abertas mantêm a conta anterior."
                    else:
                        login(number)
                        input("Enter para voltar ")
            elif answer in {str(i) for i in range(1, len(entries) + 1)}:
                item = entries[int(answer)-1]
                if selected:
                    if attach(*find(selected.name, item.key)):
                        error = "Sessão encerrada."
                    if os.environ.get("TMUX"):
                        return 0
                else:
                    selected = item
            else:
                error = "Escolha uma opção da lista."
        except (OSError, ValueError) as exc:
            error = str(exc)


def main(args):
    os.umask(0o077)
    try:
        if not args:
            return menu()
        if args == ["list"]:
            for p in projects():
                print(p.name)
            return 0
        if args == ["pin"]:
            enroll()
            return 0
        if args[0] == "supabase" and len(args) <= 2:
            return login(*args[1:])
        if args[0] == "conta" and 2 <= len(args) <= 3:
            path, _ = find(args[1], "shell")
            print("Conta " + account(path, *args[2:]))
            return 0
        if len(args) == 3 and args[0] in ("open", "_run"):
            return (attach if args[0] == "open" else launch)(*find(*args[1:]))
        print("hub  |  hub list  |  hub pin  |  hub supabase [1|2]  |  hub conta PROJETO [1|2]  |  hub open PROJETO AÇÃO")
        return 2
    except (KeyboardInterrupt, EOFError):
        print()
        return 0
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
