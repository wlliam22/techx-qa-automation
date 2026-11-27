import argparse
import base64
import json
import os
import re
import shutil
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, Route

ENV_PATH = Path(".env")
AUTH_DIR = Path("auth")

load_dotenv(ENV_PATH)

WEB_URL = os.getenv("DOCAPPOINT_WEB_URL", "https://docappoint-git-staging-tech-x.vercel.app").rstrip("/")
API_URL = os.getenv("DOCA_API_URL", "https://test-docappoint.techxmx.com").rstrip("/")
VERCEL_BYPASS = os.getenv("VERCEL_DOCAPPOINT_BYPASS_SECRET")

# ==============================================================================
# MAPEO DE ROLES -> VARIABLES .env
# ✅ CAMBIO 1: cada rol escribe SOLO sus propios tokens (sin cruces admin/doctor).
# ✅ CAMBIO 2: doctor actualiza AMBOS tokens de médico (WILLIAM y PAUL).
# ✅ CAMBIO 3: patient actualiza A y B si existen en .env.
# ✅ CAMBIO 4: lab actualiza DOCA_ID_LAB_REAL y DOCA_ID_LAB si aplica.
# ==============================================================================
ROLES_CONFIG = {
    "admin": {
        "email_env": "DOCA_ADMIN_EMAIL",
        "pass_env": "DOCA_ADMIN_PASSWORD",
        "jwt_envs": ["STAGING_JWT_TOKEN_ADMIN"],  # ✅ ya NO toca tokens de médico
        "id_env": "DOCA_ID_ADMIN",
        "state_file": AUTH_DIR / "docappoint_admin.json",
    },
    "doctor": {
        "email_env": "DOCA_DOCTOR_EMAIL",
        "pass_env": "DOCA_DOCTOR_PASSWORD",
        # ✅ actualiza ambos tokens de médico con la MISMA sesión de doctor
        "jwt_envs": ["STAGING_JWT_TOKEN_MEDICO2_PAUL", "STAGING_JWT_TOKEN_MEDICO_WILLIAM"],
        "id_env": "DOCA_ID_DOCTOR",
        "state_file": AUTH_DIR / "docappoint_doctor.json",
    },
    "patient": {
        "email_env": "DOCA_PACIENTE_EMAIL",
        "pass_env": "DOCA_PACIENTE_PASSWORD",
        "jwt_envs": ["STAGING_JWT_TOKEN_PACIENTE"],
        "id_env": "DOCA_ID_PACIENTE_B",  # ✅ conserva B como principal
        # ✅ además escribe DOCA_ID_PACIENTE_A si el .env lo declara (misma cuenta)
        "extra_id_envs": ["DOCA_ID_PACIENTE_A"],
        "state_file": AUTH_DIR / "docappoint_patient.json",
    },
    "lab": {
        "email_env": "DOCA_LAB_EMAIL",
        "pass_env": "DOCA_LAB_PASSWORD",
        "jwt_envs": ["STAGING_JWT_TOKEN_LAB"],
        "id_env": "DOCA_ID_LAB_REAL",
        "extra_id_envs": ["DOCA_ID_LAB"],  # ✅ actualiza también DOCA_ID_LAB si existe
        "state_file": AUTH_DIR / "docappoint_lab.json",
    },
    "asistente": {
        "email_env": "DOCA_ASISTENTE_EMAIL",
        "pass_env": "DOCA_ASISTENTE_PASSWORD",
        "jwt_envs": ["STAGING_JWT_TOKEN_ASISTENTE"],
        "id_env": None,
        "extra_id_envs": ["DOCA_ID_ASISTENTE"],  # ✅ opcional
        "state_file": AUTH_DIR / "docappoint_asistente.json",
    },
}

JWT_REGEX = re.compile(r"eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


def _find_jwt(obj) -> str | None:
    """Busca recursivamente un JWT válido dentro de un JSON o string."""
    if isinstance(obj, str):
        m = JWT_REGEX.search(obj)
        return m.group(0) if m else None
    if isinstance(obj, dict):
        for key in ("token", "accessToken", "jwt", "access_token"):
            if key in obj and isinstance(obj[key], str):
                m = JWT_REGEX.search(obj[key])
                if m:
                    return m.group(0)
        for val in obj.values():
            found = _find_jwt(val)
            if found:
                return found
    if isinstance(obj, list):
        for item in obj:
            found = _find_jwt(item)
            if found:
                return found
    return None


def _decode_jwt_payload(token: str) -> dict:
    """Decodifica el payload del JWT sin librerías externas para leer el user id."""
    payload_b64 = token.split(".")[1]
    payload_b64 += "=" * (-len(payload_b64) % 4)
    return json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))


def _update_env_file(updates: dict[str, str]) -> None:
    """Actualiza .env in-place creando respaldo .env.bak y respetando el formato."""
    if not ENV_PATH.exists():
        raise FileNotFoundError("🚨 No se encontró el archivo .env en la raíz del proyecto.")

    shutil.copy2(ENV_PATH, ENV_PATH.with_suffix(".env.bak"))
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines(keepends=True)
    updated_keys = set()
    new_lines = []

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                new_lines.append(f"{key}={updates[key]}\n")
                updated_keys.add(key)
                continue
        new_lines.append(line)

    for key, val in updates.items():
        if key not in updated_keys:
            new_lines.append(f"{key}={val}\n")

    ENV_PATH.write_text("".join(new_lines), encoding="utf-8")


def _read_env_keys() -> set[str]:
    """Lee las claves existentes en .env para no inventar variables opcionales."""
    if not ENV_PATH.exists():
        return set()
    keys = set()
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            keys.add(stripped.split("=", 1)[0].strip())
    return keys


def refresh_roles(selected_roles: list[str], headless: bool = True) -> None:
    AUTH_DIR.mkdir(parents=True, exist_ok=True)
    env_updates: dict[str, str] = {}
    existing_keys = _read_env_keys()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)

        for role_name in selected_roles:
            cfg = ROLES_CONFIG[role_name]
            email = os.getenv(cfg["email_env"])
            password = os.getenv(cfg["pass_env"])

            if not email or not password:
                print(f"⚠️  [{role_name}] Saltado: faltan {cfg['email_env']} o {cfg['pass_env']} en .env")
                continue

            print(f"🔐 [{role_name}] Iniciando sesión como '{email}'...")
            context = browser.new_context(base_url=WEB_URL)

            if VERCEL_BYPASS:
                def _vercel_handler(route: Route):
                    headers = route.request.headers.copy()
                    headers["x-vercel-protection-bypass"] = VERCEL_BYPASS
                    headers["x-vercel-set-bypass-cookie"] = "true"
                    route.continue_(headers=headers)

                context.route("**/*vercel.app/**", _vercel_handler)

            page = context.new_page()
            captured_jwt: list[str] = []

            def _on_response(resp):
                if resp.request.method == "POST" and API_URL in resp.url and resp.status in (200, 201):
                    try:
                        token = _find_jwt(resp.json())
                        if token:
                            captured_jwt.append(token)
                    except Exception:
                        pass

            page.on("response", _on_response)

            try:
                # ✅ CAMBIO 5: domcontentloaded + espera explícita (Mapa.md §3 evita networkidle)
                page.goto("/login", wait_until="domcontentloaded", timeout=30000)
                page.get_by_role("textbox", name="Ingrese aquí su correo o usuario").fill(email)
                page.get_by_role("textbox", name="Ingrese aquí su contraseña").fill(password)
                page.get_by_role("button", name="Iniciar Sesión").click()

                # Esperar salida de /login
                page.wait_for_url(lambda url: "/login" not in url, timeout=20000)
                # ✅ CAMBIO 6: reemplazo de networkidle por espera acotada
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=5000)
                except Exception:
                    pass

                # Fallback: buscar JWT en localStorage si no vino en el body del POST
                token = captured_jwt[-1] if captured_jwt else None
                if not token:
                    ls_dump = page.evaluate("() => JSON.stringify(window.localStorage)")
                    token = _find_jwt(ls_dump)

                if not token:
                    print(f"❌ [{role_name}] Login completado pero no se encontró JWT.")
                    continue

                payload = _decode_jwt_payload(token)
                user_id = str(payload.get("id") or "")

                # Guardar storage_state para E2E
                context.storage_state(path=str(cfg["state_file"]))

                # ✅ CAMBIO 7: escribe todos los jwt_envs del rol
                for jwt_key in cfg["jwt_envs"]:
                    env_updates[jwt_key] = token

                # ✅ CAMBIO 8: escribe id_env principal y extra_id_envs SOLO si ya existen en .env
                if cfg.get("id_env") and user_id:
                    env_updates[cfg["id_env"]] = user_id
                for extra_key in cfg.get("extra_id_envs", []):
                    if extra_key in existing_keys and user_id:
                        env_updates[extra_key] = user_id

                extra_msg = ""
                if cfg.get("extra_id_envs"):
                    touched = [k for k in cfg["extra_id_envs"] if k in existing_keys]
                    if touched:
                        extra_msg = f" | extras: {', '.join(touched)}"
                print(f"✅ [{role_name}] OK | ID: {user_id} | State: {cfg['state_file']}{extra_msg}")

            except Exception as exc:
                print(f"❌ [{role_name}] Error en login: {exc}")
            finally:
                context.close()

        browser.close()

    if env_updates:
        _update_env_file(env_updates)
        print(f"\n💾 .env actualizado ({len(env_updates)} variables). Respaldo guardado en .env.bak")
        for k in sorted(env_updates):
            print(f"   • {k}")
    else:
        print("\n⚠️ No se actualizó ninguna variable en .env.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Refresca sesiones E2E, storage_state y JWTs de Docappoint.")
    parser.add_argument(
        "--roles",
        nargs="+",
        choices=list(ROLES_CONFIG.keys()),
        default=list(ROLES_CONFIG.keys()),
        help="Roles a refrescar (por defecto todos).",
    )
    parser.add_argument("--headed", action="store_true", help="Ejecutar navegador visible para depurar.")
    args = parser.parse_args()
    refresh_roles(args.roles, headless=not args.headed)