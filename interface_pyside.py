import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


# ============================================================
# TEMA (cores e estilos em um só lugar)
# ============================================================

COR_PRINCIPAL = "#243247"
COR_PRINCIPAL_HOVER = "#354b69"
COR_FUNDO = "#f2f4f7"
COR_CARTAO = "#ffffff"
COR_BORDA = "#d0d7e2"
COR_TEXTO = "#243247"
COR_TEXTO_SUAVE = "#687589"

ESTILO_GERAL = f"""
    QMainWindow, QDialog, QWidget#fundo {{
        background-color: {COR_FUNDO};
    }}

    QLabel {{
        color: {COR_TEXTO};
    }}

    QLabel#titulo {{
        font-size: 20px;
        font-weight: bold;
        color: {COR_TEXTO};
    }}

    QLabel#subtitulo {{
        font-size: 12px;
        color: {COR_TEXTO_SUAVE};
    }}

    QLabel#secao {{
        font-size: 11px;
        font-weight: bold;
        color: {COR_TEXTO_SUAVE};
    }}

    QLineEdit {{
        background-color: white;
        border: 1px solid {COR_BORDA};
        border-radius: 5px;
        padding: 6px;
        min-height: 20px;
    }}

    QPushButton {{
        background-color: {COR_PRINCIPAL};
        color: white;
        font-size: 11pt;
        font-weight: bold;
        border: none;
        border-radius: 6px;
        padding: 8px;
        min-height: 24px;
    }}

    QPushButton:hover {{
        background-color: {COR_PRINCIPAL_HOVER};
    }}

    QPushButton#secundario {{
        background-color: white;
        color: {COR_TEXTO};
        border: 1px solid {COR_BORDA};
    }}

    QPushButton#secundario:hover {{
        background-color: #e8ecf2;
    }}

    QFrame#cabecalho {{
        background-color: {COR_PRINCIPAL};
        border-radius: 8px;
    }}

    QFrame#cabecalho QLabel {{
        color: white;
    }}

    QFrame#cartao {{
        background-color: {COR_CARTAO};
        border: 1px solid {COR_BORDA};
        border-radius: 8px;
    }}

    QFrame#cartao QLabel {{
        border: none;
    }}
"""


# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================

def obter_app():
    app = QApplication.instance()

    if app is None:
        app = QApplication(sys.argv)

    return app


def criar_rotulo(texto, nome_objeto=None, centralizado=False):
    rotulo = QLabel(texto)

    if nome_objeto:
        rotulo.setObjectName(nome_objeto)

    if centralizado:
        rotulo.setAlignment(Qt.AlignmentFlag.AlignCenter)

    rotulo.setWordWrap(True)

    return rotulo


def criar_botao(texto, funcao=None, secundario=False, altura=40):
    botao = QPushButton(texto)
    botao.setMinimumHeight(altura)
    botao.setCursor(Qt.CursorShape.PointingHandCursor)

    if secundario:
        botao.setObjectName("secundario")

    if funcao is not None:
        botao.clicked.connect(lambda checked=False: funcao())

    return botao


# ============================================================
# TELA DE CADASTRO DA EMPRESA
# ============================================================

def criar_tela_cadastro(janela_pai, cadastrar_usuario):
    cadastro = QDialog(janela_pai)
    cadastro.setWindowTitle("Criar cadastro")
    cadastro.setFixedSize(400, 450)
    cadastro.setStyleSheet(ESTILO_GERAL)

    layout = QVBoxLayout(cadastro)
    layout.setContentsMargins(35, 20, 35, 20)
    layout.setSpacing(8)

    layout.addWidget(criar_rotulo("CRIAR CADASTRO", "titulo", True))
    layout.addWidget(criar_rotulo(
        "Cadastre sua empresa e crie o perfil Administrador.",
        "subtitulo",
        True
    ))
    layout.addSpacing(8)

    def criar_campo(texto, senha=False):
        layout.addWidget(QLabel(texto))

        campo = QLineEdit()

        if senha:
            campo.setEchoMode(QLineEdit.EchoMode.Password)

        layout.addWidget(campo)

        return campo

    campo_nome = criar_campo("Nome da empresa:")
    campo_email = criar_campo("E-mail:")
    campo_senha = criar_campo("Senha do Administrador:", True)
    campo_confirmar = criar_campo("Confirmar senha:", True)

    def salvar_cadastro():
        nome = campo_nome.text().strip()
        email = campo_email.text().strip()
        senha = campo_senha.text()
        confirmar = campo_confirmar.text()

        if not nome or not email or not senha or not confirmar:
            QMessageBox.warning(
                cadastro,
                "Atenção",
                "Preencha todos os campos!"
            )
            return

        if senha != confirmar:
            QMessageBox.warning(
                cadastro,
                "Erro",
                "As senhas não são iguais!"
            )
            return

        try:
            cadastrar_usuario(nome, email, senha)

        except ValueError as erro:
            QMessageBox.critical(cadastro, "Erro no cadastro", str(erro))
            return

        except (OSError, TypeError) as erro:
            QMessageBox.critical(cadastro, "Erro ao salvar", str(erro))
            return

        QMessageBox.information(
            cadastro,
            "Cadastro realizado",
            "Cadastro criado com sucesso!\n"
            "Agora clique em 'Já sou cadastrado' para entrar."
        )

        cadastro.accept()

    layout.addSpacing(10)
    layout.addWidget(criar_botao("Criar cadastro", salvar_cadastro))

    cadastro.exec()


# ============================================================
# TELA DE SELEÇÃO DE PERFIL
# ============================================================

def criar_tela_perfis(
    janela_pai,
    empresa,
    perfis,
    login_perfil,
    ao_login_sucesso
):
    email = empresa["email"]

    tela = QDialog(janela_pai)
    tela.setWindowTitle("Selecionar perfil")
    tela.setFixedSize(400, 380)
    tela.setStyleSheet(ESTILO_GERAL)

    layout = QVBoxLayout(tela)
    layout.setContentsMargins(25, 20, 25, 20)
    layout.setSpacing(10)

    layout.addWidget(criar_rotulo(
        f"{empresa.get('nome', 'Empresa')}\n{empresa.get('email', '')}",
        "subtitulo",
        True
    ))

    layout.addWidget(criar_rotulo(
        "QUEM VAI UTILIZAR O SISTEMA?",
        "titulo",
        True
    ))

    layout.addWidget(QLabel("Selecione seu perfil:"))

    lembrar_checkbox = QCheckBox("Lembrar de mim neste computador")
    layout.addWidget(lembrar_checkbox)

    def selecionar_perfil(perfil):
        if perfil.get("bloqueado", False):
            QMessageBox.warning(
                tela,
                "Perfil bloqueado",
                "Este perfil está bloqueado pelo administrador."
            )
            return

        senha, confirmado = QInputDialog.getText(
            tela,
            "Senha do perfil",
            f"Digite a senha de {perfil['nome']}:",
            QLineEdit.EchoMode.Password
        )

        if not confirmado:
            return

        if not senha:
            QMessageBox.warning(tela, "Atenção", "Digite sua senha.")
            return

        try:
            usuario = login_perfil(email, perfil["id"], senha)

        except (ValueError, OSError, TypeError) as erro:
            QMessageBox.warning(tela, "Erro no acesso", str(erro))
            return

        if not usuario:
            QMessageBox.critical(
                tela,
                "Senha incorreta",
                "A senha deste perfil está incorreta."
            )
            return

        lembrar = lembrar_checkbox.isChecked()

        tela.accept()
        janela_pai.close()

        ao_login_sucesso(usuario, lembrar)

    for perfil in perfis:
        nome = perfil["nome"]

        if perfil.get("bloqueado", False):
            nome += " (BLOQUEADO)"

        layout.addWidget(
            criar_botao(
                nome,
                lambda p=perfil: selecionar_perfil(p)
            )
        )

    layout.addStretch()
    layout.addWidget(criar_botao("Voltar", tela.reject, secundario=True))

    tela.exec()


# ============================================================
# TELA DE LOGIN
# ============================================================

def criar_tela_login(
    login_usuario,
    cadastrar_usuario,
    listar_perfis,
    login_perfil,
    ao_login_sucesso
):
    obter_app()

    janela = QMainWindow()
    janela.setWindowTitle("Sistema de Certidões")
    janela.setFixedSize(420, 330)
    janela.setStyleSheet(ESTILO_GERAL)

    central = QWidget()
    central.setObjectName("fundo")
    janela.setCentralWidget(central)

    layout = QVBoxLayout(central)
    layout.setContentsMargins(40, 25, 40, 25)
    layout.setSpacing(12)

    layout.addWidget(criar_rotulo("SISTEMA DE CERTIDÕES", "titulo", True))
    layout.addWidget(criar_rotulo(
        "Bem-vindo! Escolha uma opção para continuar.",
        "subtitulo",
        True
    ))
    layout.addSpacing(12)

    def mostrar_perfis(empresa):
        perfis = listar_perfis(empresa["email"])

        if not perfis:
            QMessageBox.warning(
                janela,
                "Perfis",
                "Nenhum perfil foi encontrado nesta empresa."
            )
            return

        criar_tela_perfis(
            janela,
            empresa,
            perfis,
            login_perfil,
            ao_login_sucesso
        )

    def entrar_cadastrado():
        email, confirmado = QInputDialog.getText(
            janela,
            "Já sou cadastrado",
            "Digite o e-mail da empresa:"
        )

        if not confirmado:
            return

        email = email.strip().lower()

        if not email:
            QMessageBox.warning(
                janela,
                "Atenção",
                "Digite o e-mail da empresa."
            )
            return

        try:
            empresa = login_usuario(email)

        except (ValueError, OSError, TypeError) as erro:
            QMessageBox.warning(janela, "Erro", str(erro))
            return

        if not empresa:
            QMessageBox.warning(
                janela,
                "Cadastro não encontrado",
                "Este e-mail não está cadastrado.\n"
                "Clique em 'Criar cadastro' para começar."
            )
            return

        mostrar_perfis(empresa)

    layout.addWidget(criar_botao("Já sou cadastrado", entrar_cadastrado))

    layout.addWidget(
        criar_botao(
            "Criar cadastro",
            lambda: criar_tela_cadastro(janela, cadastrar_usuario)
        )
    )

    layout.addStretch()

    return janela


# ============================================================
# TELA PRINCIPAL
# ============================================================

def criar_cabecalho(usuario):
    nome_empresa = usuario.get("empresa_nome", "Empresa")
    email_empresa = usuario.get("empresa_email", "")
    nome_perfil = usuario.get("perfil_nome", "Usuário")

    cabecalho = QFrame()
    cabecalho.setObjectName("cabecalho")

    layout = QVBoxLayout(cabecalho)
    layout.setContentsMargins(25, 18, 25, 18)
    layout.setSpacing(4)

    titulo = criar_rotulo("SISTEMA DE CERTIDÕES", centralizado=True)
    titulo.setStyleSheet("font-size: 24px; font-weight: bold;")

    dados = criar_rotulo(
        f"{nome_empresa}  |  {email_empresa}  |  Usuário: {nome_perfil}",
        centralizado=True
    )
    dados.setStyleSheet("font-size: 12px;")

    subtitulo = criar_rotulo(
        "Gerenciamento de clientes e certidões",
        centralizado=True
    )
    subtitulo.setStyleSheet("font-size: 12px;")

    layout.addWidget(titulo)
    layout.addWidget(dados)
    layout.addWidget(subtitulo)

    return cabecalho


def criar_secao(titulo, botoes):
    """Cria um cartão com um título e uma linha de botões.

    botoes: lista de (texto, função).
    """
    cartao = QFrame()
    cartao.setObjectName("cartao")

    layout = QVBoxLayout(cartao)
    layout.setContentsMargins(18, 14, 18, 16)
    layout.setSpacing(10)

    layout.addWidget(criar_rotulo(titulo, "secao"))

    linha = QHBoxLayout()
    linha.setSpacing(12)

    for texto, funcao in botoes:
        linha.addWidget(criar_botao(texto, funcao, altura=48))

    layout.addLayout(linha)

    return cartao


def criar_janela(
    acessar_sites,
    ver_certidoes,
    importar_pdf,
    abrir_clientes,
    cadastrar_certidao,
    abrir_central_notas_fiscais,
    abrir_automacao_cnpjs,
    sair_conta,
    usuario
):
    janela = QMainWindow()
    janela.setWindowTitle("Sistema de Certidões")
    janela.resize(1000, 650)
    janela.setMinimumSize(800, 560)
    janela.setStyleSheet(ESTILO_GERAL)

    central = QWidget()
    central.setObjectName("fundo")
    janela.setCentralWidget(central)

    layout = QVBoxLayout(central)
    layout.setContentsMargins(45, 30, 45, 30)
    layout.setSpacing(15)

    layout.addWidget(criar_cabecalho(usuario))

    layout.addWidget(criar_secao(
        "CLIENTES",
        [
            ("Clientes cadastrados", abrir_clientes),
        ]
    ))

    layout.addWidget(criar_secao(
        "CERTIDÕES",
        [
            ("Cadastrar certidão", cadastrar_certidao),
            ("Certidões cadastradas", ver_certidoes),
            ("Importar PDF", importar_pdf),
            ("Acessar sites oficiais", acessar_sites),
        ]
    ))

    layout.addWidget(criar_secao(
        "NOTAS FISCAIS",
        [
            ("Central de Notas Fiscais", abrir_central_notas_fiscais),
        ]
    ))

    layout.addWidget(criar_secao(
        "AUTOMAÇÃO DE CNPJs",
        [
            ("Importar CNPJs e preparar lote", abrir_automacao_cnpjs),
        ]
    ))

    layout.addStretch()

    rodape = QHBoxLayout()
    rodape.addStretch()
    rodape.addWidget(
        criar_botao("Sair da conta", sair_conta, secundario=True)
    )

    layout.addLayout(rodape)

    return janela
