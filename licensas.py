
import hashlib
import secrets
import json
import hmac
import uuid
import sys
import os

from pathlib import Path


PASTA_PROJETO = (Path(sys.executable).resolve().parent
                 if getattr(sys, "frozen", False)
                 else Path(__file__).resolve().parent)
ARQUIVO_LICENCAS = PASTA_PROJETO / "licencas.json"


# ============================================================
# SENHAS
# ============================================================

def gerar_hash_senha(senha):
    salt = secrets.token_bytes(16)

    senha_hash = hashlib.pbkdf2_hmac(
        "sha256",
        senha.encode("utf-8"),
        salt,
        200000
    )

    return salt.hex() + ":" + senha_hash.hex()


def verificar_senha(senha_digitada, senha_hash_salva):
    try:
        salt_hex, hash_original = senha_hash_salva.split(":")
        salt = bytes.fromhex(salt_hex)

        novo_hash = hashlib.pbkdf2_hmac(
            "sha256",
            senha_digitada.encode("utf-8"),
            salt,
            200000
        )

        return hmac.compare_digest(novo_hash.hex(), hash_original)

    except (ValueError, AttributeError):
        return False


# ============================================================
# ARQUIVOS E COMPATIBILIDADE
# ============================================================

def carregar_usuarios():
    if not ARQUIVO_LICENCAS.exists():
        return []

    with open(ARQUIVO_LICENCAS, "r", encoding="utf-8") as arquivo:
        usuarios = json.load(arquivo)

    alterou = False

    for empresa in usuarios:
        email = empresa.get("email", "").strip().lower()

        if empresa.get("email") != email:
            empresa["email"] = email
            alterou = True

        if "perfis" not in empresa:
            senha_antiga = empresa.get("senha_hash")

            if not senha_antiga:
                raise ValueError(
                    f"Não foi possível recuperar os perfis de {email}."
                )

            empresa["perfis"] = [{
                "id": str(uuid.uuid4()),
                "nome": "Administrador",
                "senha_hash": senha_antiga,
                "tipo": "administrador",
                "bloqueado": False
            }]

            alterou = True

        empresa.setdefault("tipo_conta", "empresa")
        empresa.setdefault("certidoes_utilizadas", 0)

        if "senha_hash" in empresa:
            del empresa["senha_hash"]
            alterou = True

    if alterou:
        salvar_usuarios(usuarios)

    return usuarios


def salvar_usuarios(usuarios):
    temporario = ARQUIVO_LICENCAS.with_suffix(".json.tmp")
    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(
            usuarios,
            arquivo,
            indent=4,
            ensure_ascii=False
        )
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.replace(temporario, ARQUIVO_LICENCAS)


# ============================================================
# CADASTRO DA EMPRESA
# ============================================================

def cadastrar_usuario(nome, email, senha):
    usuarios = carregar_usuarios()

    nome = nome.strip()
    email = email.strip().lower()

    if not nome or not email or not senha:
        raise ValueError("Preencha todos os campos do cadastro.")

    for usuario in usuarios:
        if usuario["email"].strip().lower() == email:
            raise ValueError("Este e-mail já está cadastrado!")

    perfil_admin = {
        "id": str(uuid.uuid4()),
        "nome": "Administrador",
        "senha_hash": gerar_hash_senha(senha),
        "tipo": "administrador",
        "bloqueado": False
    }

    empresa = {
        "tipo_conta": "empresa",
        "nome": nome,
        "email": email,
        "certidoes_utilizadas": 0,
        "perfis": [perfil_admin]
    }

    usuarios.append(empresa)
    salvar_usuarios(usuarios)

    return empresa


# ============================================================
# LOGIN DA EMPRESA
# ============================================================

def login_usuario(email):
    usuarios = carregar_usuarios()
    email = email.strip().lower()

    if not email:
        return None

    for empresa in usuarios:
        if empresa["email"].strip().lower() == email:
            return empresa

    return None


# ============================================================
# LISTAR PERFIS
# ============================================================

def listar_perfis(email_empresa):
    usuarios = carregar_usuarios()
    email_empresa = email_empresa.strip().lower()

    for empresa in usuarios:
        if empresa["email"].strip().lower() == email_empresa:
            return [
                {
                    "id": perfil["id"],
                    "nome": perfil["nome"],
                    "tipo": perfil["tipo"],
                    "bloqueado": perfil.get("bloqueado", False)
                }
                for perfil in empresa["perfis"]
            ]

    return []


# ============================================================
# LOGIN INDIVIDUAL
# ============================================================

def login_perfil(email_empresa, perfil_id, senha):
    usuarios = carregar_usuarios()
    email_empresa = email_empresa.strip().lower()

    for empresa in usuarios:
        if empresa["email"].strip().lower() != email_empresa:
            continue

        for perfil in empresa["perfis"]:
            if perfil["id"] != perfil_id:
                continue

            if perfil.get("bloqueado", False):
                raise ValueError(
                    "Este perfil está bloqueado pelo administrador."
                )

            if not verificar_senha(senha, perfil["senha_hash"]):
                return None

            return {
                "empresa_email": empresa["email"],
                "empresa_nome": empresa["nome"],
                "perfil_id": perfil["id"],
                "perfil_nome": perfil["nome"],
                "tipo": perfil["tipo"]
            }

    return None


# ============================================================
# CERTIDÕES
# ============================================================

def verificar_limite_certidoes(email_empresa):
    empresa = login_usuario(email_empresa)

    if empresa:
        return True

    raise ValueError("Conta empresarial não encontrada.")


def registrar_certidao_utilizada(email_empresa):
    usuarios = carregar_usuarios()
    email_empresa = email_empresa.strip().lower()

    for empresa in usuarios:
        if empresa["email"].strip().lower() == email_empresa:
            empresa["certidoes_utilizadas"] = (
                empresa.get("certidoes_utilizadas", 0) + 1
            )

            salvar_usuarios(usuarios)

            return empresa["certidoes_utilizadas"]

    raise ValueError("Conta empresarial não encontrada.")


# ============================================================
# ADICIONAR PERFIL
# ============================================================

def cadastrar_perfil(email_empresa, nome, senha):
    usuarios = carregar_usuarios()
    email_empresa = email_empresa.strip().lower()
    nome = nome.strip()

    if not nome or not senha:
        raise ValueError("Informe o nome e a senha do perfil.")

    for empresa in usuarios:
        if empresa["email"].strip().lower() == email_empresa:
            perfil = {
                "id": str(uuid.uuid4()),
                "nome": nome,
                "senha_hash": gerar_hash_senha(senha),
                "tipo": "funcionario",
                "bloqueado": False
            }

            empresa["perfis"].append(perfil)
            salvar_usuarios(usuarios)

            return perfil

    raise ValueError("Conta empresarial não encontrada.")


# ============================================================
# BLOQUEAR OU DESBLOQUEAR PERFIL
# ============================================================

def alterar_bloqueio_perfil(email_empresa, perfil_id, bloqueado):
    usuarios = carregar_usuarios()
    email_empresa = email_empresa.strip().lower()

    for empresa in usuarios:
        if empresa["email"].strip().lower() == email_empresa:
            for perfil in empresa["perfis"]:
                if perfil["id"] == perfil_id:
                    if perfil["tipo"] == "administrador":
                        raise ValueError(
                            "O administrador não pode ser bloqueado."
                        )

                    perfil["bloqueado"] = bool(bloqueado)
                    salvar_usuarios(usuarios)

                    return True

    raise ValueError("Perfil não encontrado.")


# ============================================================
# EXCLUIR PERFIL
# ============================================================

def excluir_perfil(email_empresa, perfil_id):
    usuarios = carregar_usuarios()
    email_empresa = email_empresa.strip().lower()

    for empresa in usuarios:
        if empresa["email"].strip().lower() == email_empresa:
            for perfil in empresa["perfis"]:
                if perfil["id"] == perfil_id:
                    if perfil["tipo"] == "administrador":
                        raise ValueError(
                            "O perfil Administrador não pode ser excluído."
                        )

                    empresa["perfis"].remove(perfil)
                    salvar_usuarios(usuarios)

                    return True

    raise ValueError("Perfil não encontrado.")

# ============================================================
# RECUPERAR PERFIL LEMBRADO
# ============================================================

def obter_perfil_lembrado(email_empresa, perfil_id):
    """
    Localiza uma empresa e um perfil pelo e-mail e ID.
    Retorna os dados necessários para iniciar a sessão
    sem solicitar a senha novamente.
    """

    usuarios = carregar_usuarios()

    email_empresa = email_empresa.strip().lower()

    for empresa in usuarios:

        if empresa.get("email", "").strip().lower() != email_empresa:
            continue

        perfis = empresa.get("perfis", [])

        for perfil in perfis:

            if perfil.get("id") != perfil_id:
                continue

            # Não permite entrada automática em perfil bloqueado.
            if perfil.get("bloqueado", False):
                return None

            return {
                "empresa_email": empresa["email"],
                "empresa_nome": empresa["nome"],
                "perfil_id": perfil["id"],
                "perfil_nome": perfil["nome"],
                "tipo": perfil["tipo"]
            }

    return None