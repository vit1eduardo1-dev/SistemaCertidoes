import json
import os
import re
import shutil
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None  # Leitura automática de texto fica indisponível sem pypdf

from interface_pyside import criar_janela, criar_tela_login
from notas_fiscais import abrir_central_notas_fiscais
from AUTOMACAO_CNPJ.emissao_federal import abrir_emissao_federal
from AUTOMACAO_CNPJ.automacao_cnpjs import abrir_automacao_cnpjs
from licensas import (
    login_usuario,
    cadastrar_usuario,
    listar_perfis,
    login_perfil,
    obter_perfil_lembrado
)

# Este módulo reúne regras e operações do sistema. A inicialização visual
# depende de interface_pyside.py, que deve fornecer criar_janela e criar_tela_login.


# ============================================================
# SESSÃO LEMBRADA
# ============================================================

def carregar_sessao():
    if not ARQUIVO_SESSAO.exists():
        return None

    try:
        with open(ARQUIVO_SESSAO, "r", encoding="utf-8") as arquivo:
            sessao = json.load(arquivo)

        if not isinstance(sessao, dict):
            return None

        if not sessao.get("email") or not sessao.get("perfil_id"):
            return None

        return sessao

    except (OSError, json.JSONDecodeError):
        return None


def salvar_sessao(usuario):
    sessao = {
        "email": usuario["empresa_email"],
        "perfil_id": usuario["perfil_id"]
    }

    temporario = ARQUIVO_SESSAO.with_suffix(".tmp")

    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(sessao, arquivo, indent=4, ensure_ascii=False)
        arquivo.flush()
        os.fsync(arquivo.fileno())

    os.replace(temporario, ARQUIVO_SESSAO)


def limpar_sessao():
    try:
        ARQUIVO_SESSAO.unlink(missing_ok=True)
    except OSError as erro:
        print(f"Não foi possível limpar a sessão: {erro}")

# ============================================================
# CAMINHOS E CONFIGURAÇÕES
# ============================================================
PASTA_DOWNLOADS = Path.home() / "Downloads"
PASTA_PROJETO = (Path(sys.executable).resolve().parent
                 if getattr(sys, "frozen", False)
                 else Path(__file__).resolve().parent)

ARQUIVO_DADOS = PASTA_PROJETO / "dados.json"
ARQUIVO_SESSAO = PASTA_PROJETO / "sessao.json"

PASTA_BACKUPS = PASTA_PROJETO / "backups"
PASTA_PDFS = PASTA_PROJETO / "documentos_pdf"

PASTA_BACKUPS.mkdir(parents=True, exist_ok=True)
PASTA_PDFS.mkdir(parents=True, exist_ok=True)

MAX_BACKUPS = 20
DIAS_ALERTA = 30

tela_login_atual = None

# (código, rótulo mostrado na tela, endereço do portal)
PORTAIS = [
    (
        "Federal",
        "Federal (Receita)",
        "https://servicos.receitafederal.gov.br/servico/certidoes",
    ),
    (
        "Estadual_Goias",
        "Estadual de Goiás",
        "https://www.go.gov.br/servicos-digitais/economia/emitir-certidao-negativa-de-debitos/emitir-certidao-negativa",
    ),
    (
        "Municipal_Goiania",
        "Municipal de Goiânia",
        "https://www.goiania.go.gov.br/html/certidao/cer03.htm",
    ),
    (
        "Trabalhista_CNDT",
        "Trabalhista (CNDT)",
        "https://cndt-certidao.tst.jus.br/",
    ),
    (
        "FGTS",
        "FGTS (Caixa)",
        "https://consulta-crf.caixa.gov.br/consultacrf/pages/consultaEmpregador.jsf",
    ),
]

# As certidões são salvas com o RÓTULO (ex.: "Federal (Receita)"),
# por isso os filtros usam os rótulos e não os códigos.
ROTULOS_TIPOS = [rotulo for _codigo, rotulo, _url in PORTAIS]

# Palavras que ajudam a sugerir o tipo da certidão lendo o texto do PDF
TERMOS_TIPO_CERTIDAO = [
    (
        "Federal",
        (
            "receita federal",
            "tributos federais",
            "dívida ativa da união",
            "divida ativa da uniao",
        ),
    ),
    ("Estadual_Goias", ("estadual", "goiás", "goias", "icms")),
    ("Municipal_Goiania", ("municipal", "goiânia", "goiania", "iptu")),
    (
        "Trabalhista_CNDT",
        (
            "cndt",
            "débitos trabalhistas",
            "debitos trabalhistas",
            "tribunal superior do trabalho",
        ),
    ),
    ("FGTS", ("fgts", "fundo de garantia")),
]

erro_leitura = None
JANELAS_ABERTAS = {}
janela = None  # Janela principal (criada em iniciar_sistema)


# ============================================================
# CARREGAR, FAZER BACKUP E SALVAR DADOS
# ============================================================
def carregar_dados():
    """Carrega empresas/clientes e certidões do dados.json."""
    global erro_leitura

    if not ARQUIVO_DADOS.exists():
        return {"empresas": [], "certidoes": []}

    try:
        with open(ARQUIVO_DADOS, "r", encoding="utf-8-sig") as arquivo:
            dados_lidos = json.load(arquivo)

        if not isinstance(dados_lidos, dict):
            raise ValueError("O conteúdo do arquivo não é um objeto JSON.")

        dados_lidos.setdefault("empresas", [])
        dados_lidos.setdefault("certidoes", [])

        if not isinstance(dados_lidos["empresas"], list):
            dados_lidos["empresas"] = []
        if not isinstance(dados_lidos["certidoes"], list):
            dados_lidos["certidoes"] = []

        # Evita que um item inválido (texto, número etc.) quebre as telas.
        dados_lidos["empresas"] = [
            item for item in dados_lidos["empresas"] if isinstance(item, dict)
        ]
        dados_lidos["certidoes"] = [
            item for item in dados_lidos["certidoes"] if isinstance(item, dict)
        ]

        return dados_lidos

    except (json.JSONDecodeError, OSError, ValueError) as erro:
        erro_leitura = str(erro)
        print(f"Não foi possível ler dados.json: {erro}")

        try:
            PASTA_BACKUPS.mkdir(parents=True, exist_ok=True)
            carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
            shutil.copy2(
                ARQUIVO_DADOS,
                PASTA_BACKUPS / f"ilegivel_{carimbo}.json",
            )
        except OSError as erro_copia:
            print(f"Não foi possível copiar o arquivo com problema: {erro_copia}")

        return {"empresas": [], "certidoes": []}


dados = carregar_dados()


def fazer_backup():
    """Copia o dados.json atual para backups antes de salvar."""
    if not ARQUIVO_DADOS.exists():
        return

    try:
        PASTA_BACKUPS.mkdir(parents=True, exist_ok=True)
        carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(
            ARQUIVO_DADOS,
            PASTA_BACKUPS / f"dados_{carimbo}.json",
        )

        backups = sorted(PASTA_BACKUPS.glob("dados_*.json"))
        for antigo in backups[:-MAX_BACKUPS]:
            antigo.unlink()
    except OSError as erro:
        # O backup é útil, mas sua falha não deve impedir o salvamento.
        print(f"Não foi possível fazer o backup: {erro}")


def salvar_dados():
    """Salva os dados com segurança, evitando JSON incompleto se houver falha."""
    PASTA_PROJETO.mkdir(parents=True, exist_ok=True)
    arquivo_temporario = ARQUIVO_DADOS.with_suffix(".json.tmp")

    # Primeiro grava em um arquivo temporário. Só depois substitui o original.
    with open(arquivo_temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=4)
        arquivo.flush()
        os.fsync(arquivo.fileno())

    fazer_backup()
    os.replace(arquivo_temporario, ARQUIVO_DADOS)


# ============================================================
# MENSAGENS E CONTROLE DE JANELAS (PySide6)
# ============================================================
def aviso(parent, titulo, texto):
    QMessageBox.warning(parent, titulo, texto)


def informacao(parent, titulo, texto):
    QMessageBox.information(parent, titulo, texto)


def erro_msg(parent, titulo, texto):
    QMessageBox.critical(parent, titulo, texto)


def perguntar(parent, titulo, texto):
    resposta = QMessageBox.question(
        parent,
        titulo,
        texto,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return resposta == QMessageBox.StandardButton.Yes


def janela_existente(chave):
    """Traz uma janela já aberta para frente, evitando cópias duplicadas."""
    existente = JANELAS_ABERTAS.get(chave)
    if existente is not None:
        try:
            if existente.isVisible():
                existente.showNormal()
                existente.raise_()
                existente.activateWindow()
                return existente
        except RuntimeError:
            pass
    JANELAS_ABERTAS.pop(chave, None)
    return None


def nova_janela(chave, titulo, largura, altura):
    """Cria uma janela secundária e a registra para não abrir duas iguais."""
    dialogo = QDialog(janela)
    dialogo.setWindowTitle(titulo)
    dialogo.resize(largura, altura)
    dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

    JANELAS_ABERTAS[chave] = dialogo

    def ao_fechar(_resultado=0, chave=chave, dialogo=dialogo):
        if JANELAS_ABERTAS.get(chave) is dialogo:
            JANELAS_ABERTAS.pop(chave, None)

    dialogo.finished.connect(ao_fechar)
    return dialogo


def criar_titulo(texto, tamanho=16):
    rotulo = QLabel(texto)
    fonte = QFont("Arial", tamanho)
    fonte.setBold(True)
    rotulo.setFont(fonte)
    rotulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return rotulo


def criar_tabela(titulos, larguras):
    """Cria uma tabela somente leitura, com seleção de linha inteira."""
    tabela = QTableWidget(0, len(titulos))
    tabela.setHorizontalHeaderLabels(titulos)
    tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    tabela.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tabela.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    tabela.verticalHeader().setVisible(False)
    for coluna, largura in enumerate(larguras):
        tabela.setColumnWidth(coluna, largura)
    tabela.horizontalHeader().setStretchLastSection(True)
    return tabela


def criar_item(texto, indice=None, cor=None):
    item = QTableWidgetItem(texto)
    if indice is not None:
        item.setData(Qt.ItemDataRole.UserRole, indice)
    if cor:
        item.setBackground(QBrush(QColor(cor)))
        item.setForeground(QBrush(QColor("#000000")))
    return item


# ============================================================
# CPF, CNPJ E FORMATAÇÃO DE CAMPOS
# ============================================================
def somente_numeros(texto, limite):
    return re.sub(r"\D", "", texto or "")[:limite]


def limpar_cnpj(texto, limite=14):
    """Mantém números/letras do CNPJ e converte letras para maiúsculas."""
    return re.sub(r"[^0-9A-Za-z]", "", texto or "").upper()[:limite]


def validar_cpf(numeros):
    if len(numeros) != 11 or not numeros.isdigit():
        return False
    if numeros == numeros[0] * 11:
        return False

    for posicao in (9, 10):
        soma = sum(
            int(numeros[i]) * (posicao + 1 - i)
            for i in range(posicao)
        )
        digito = (soma * 10) % 11
        if digito == 10:
            digito = 0
        if digito != int(numeros[posicao]):
            return False

    return True


def validar_cnpj(cnpj):
    """Valida CNPJ numérico ou alfanumérico com 14 caracteres."""
    if not re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", cnpj):
        return False
    if cnpj == cnpj[0] * 14:
        return False

    valores = [ord(caractere) - 48 for caractere in cnpj]
    pesos_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos_2 = [6] + pesos_1

    for pesos, posicao in ((pesos_1, 12), (pesos_2, 13)):
        soma = sum(valor * peso for valor, peso in zip(valores, pesos))
        resto = soma % 11
        digito = 0 if resto < 2 else 11 - resto
        if digito != valores[posicao]:
            return False

    return True


def formatar_cpf(texto):
    n = somente_numeros(texto, 11)
    if len(n) > 9:
        return f"{n[:3]}.{n[3:6]}.{n[6:9]}-{n[9:]}"
    if len(n) > 6:
        return f"{n[:3]}.{n[3:6]}.{n[6:]}"
    if len(n) > 3:
        return f"{n[:3]}.{n[3:]}"
    return n


def formatar_cnpj(texto):
    n = limpar_cnpj(texto, 14)
    if len(n) > 12:
        return f"{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}"
    if len(n) > 8:
        return f"{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:]}"
    if len(n) > 5:
        return f"{n[:2]}.{n[2:5]}.{n[5:]}"
    if len(n) > 2:
        return f"{n[:2]}.{n[2:]}"
    return n

def formatar_telefone(texto):
    n = somente_numeros(texto, 11)

    if len(n) > 10:
        return f"({n[:2]}) {n[2:7]}-{n[7:]}"

    if len(n) > 6:
        return f"({n[:2]}) {n[2:6]}-{n[6:]}"

    if len(n) > 2:
        return f"({n[:2]}) {n[2:]}"

    return n

def formatar_data(texto):
    n = somente_numeros(texto, 8)
    if len(n) > 4:
        return f"{n[:2]}/{n[2:4]}/{n[4:]}"
    if len(n) > 2:
        return f"{n[:2]}/{n[2:]}"
    return n


def adicionar_formatacao_automatica(campo, formatador, permitir_letras=False):
    """Formata o QLineEdit enquanto o usuário digita, sem o cursor pular."""

    def valido(caractere):
        return caractere.isalnum() if permitir_letras else caractere.isdigit()

    def ao_editar(texto_original):
        posicao_cursor = campo.cursorPosition()

        # Quantos números/letras existem antes do cursor
        quantidade = sum(1 for c in texto_original[:posicao_cursor] if valido(c))

        texto_formatado = formatador(texto_original)
        if texto_formatado == texto_original:
            return

        campo.blockSignals(True)
        campo.setText(texto_formatado)
        campo.blockSignals(False)

        if quantidade == 0:
            nova_posicao = 0
        else:
            encontrados = 0
            nova_posicao = len(texto_formatado)
            for indice, caractere in enumerate(texto_formatado):
                if valido(caractere):
                    encontrados += 1
                    if encontrados == quantidade:
                        nova_posicao = indice + 1
                        # Pula pontos, barras e hífens
                        while (
                            nova_posicao < len(texto_formatado)
                            and not texto_formatado[nova_posicao].isalnum()
                        ):
                            nova_posicao += 1
                        break

        campo.setCursorPosition(nova_posicao)

    # textEdited só dispara quando o usuário digita ou cola
    campo.textEdited.connect(ao_editar)


# ============================================================
# DATAS E PRAZOS DAS CERTIDÕES
# ============================================================
def ler_data(texto):
    try:
        return datetime.strptime(texto, "%d/%m/%Y").date()
    except (ValueError, TypeError):
        return None


def prazo_certidao(validade):
    """Retorna situação do prazo do documento e quantidade de dias."""
    data = ler_data(validade)
    if data is None:
        return "Não identificado", None

    dias = (data - datetime.today().date()).days
    if dias < 0:
        return "Vencida", abs(dias)
    if dias <= DIAS_ALERTA:
        return "Vencendo", dias
    return "Válida", dias


def campos_certidao(certidao):
    """Lê certidões no formato atual ou no formato antigo do JSON."""
    return {
        "cnpj": certidao.get("cnpj", ""),
        "empresa": certidao.get("empresa") or certidao.get("cnpj", "Não informado"),
        "tipo": certidao.get("tipo") or certidao.get("nome", "Não informado"),
        "emissao": certidao.get("emissao") or certidao.get("data_emissao", ""),
        "validade": certidao.get("validade") or certidao.get("data_validade", ""),
        "arquivo_pdf": certidao.get("arquivo_pdf", ""),
    }


# ============================================================
# ARQUIVOS PDF: ABRIR, COPIAR E LER O TEXTO
# ============================================================
def abrir_pdf_no_windows(caminho, parent):
    """Abre o PDF no leitor padrão do sistema operacional."""
    if not caminho or not Path(caminho).is_file():
        aviso(
            parent,
            "PDF não encontrado",
            "Esta certidão não tem um PDF acessível.",
        )
        return
    try:
        os.startfile(str(caminho))
    except (AttributeError, OSError) as erro:
        erro_msg(parent, "Erro ao abrir PDF", str(erro))


def copiar_pdf_para_pasta(arquivo_origem):
    """Copia o PDF para documentos_pdf sem substituir outro arquivo.

    Devolve o caminho do arquivo copiado. Pode levantar OSError.
    """
    arquivo_origem = Path(arquivo_origem)
    if not arquivo_origem.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {arquivo_origem}")

    PASTA_PDFS.mkdir(parents=True, exist_ok=True)
    destino = PASTA_PDFS / arquivo_origem.name
    contador = 1
    while destino.exists():
        destino = PASTA_PDFS / (
            f"{arquivo_origem.stem}_{contador}{arquivo_origem.suffix}"
        )
        contador += 1

    shutil.copy2(arquivo_origem, destino)
    return destino


def listar_pdfs_downloads():
    """Retorna o estado dos PDFs que já existem na pasta Downloads."""
    arquivos = {}
    PASTA_DOWNLOADS.mkdir(parents=True, exist_ok=True)

    for arquivo in PASTA_DOWNLOADS.glob("*.pdf"):
        try:
            estado = arquivo.stat()
            arquivos[arquivo] = (estado.st_size, estado.st_mtime_ns)
        except OSError:
            # O arquivo pode estar sendo movido ou removido pelo navegador.
            continue

    return arquivos


def iniciar_monitoramento_download(
    janela_pai,
    arquivos_antes,
    ao_encontrar,
    ao_expirar,
    tempo_limite=600,
):
    """
    Procura um PDF novo/alterado na pasta Downloads sem travar a tela.
    Usa um QTimer que confere a pasta a cada 1 segundo.
    """
    inicio = time.monotonic()
    estados_estaveis = {}

    temporizador = QTimer(janela_pai)
    temporizador.setInterval(1000)

    def verificar():
        if time.monotonic() - inicio >= tempo_limite:
            temporizador.stop()
            ao_expirar()
            return

        atuais = listar_pdfs_downloads()
        candidatos = [
            caminho
            for caminho, estado in atuais.items()
            if arquivos_antes.get(caminho) != estado
        ]

        if candidatos:
            # O PDF mais recentemente alterado é o candidato mais provável.
            candidato = max(
                candidatos,
                key=lambda caminho: atuais[caminho][1],
            )
            estado_atual = atuais[candidato]
            estado_anterior = estados_estaveis.get(candidato)

            if estado_anterior and estado_anterior["estado"] == estado_atual:
                estado_anterior["contagem"] += 1
            else:
                estados_estaveis[candidato] = {
                    "estado": estado_atual,
                    "contagem": 0,
                }

            # Duas verificações consecutivas iguais indicam que o arquivo parou
            # de crescer. Isso evita capturar um download parcial.
            if estados_estaveis[candidato]["contagem"] >= 2:
                temporizador.stop()
                ao_encontrar(candidato)

    temporizador.timeout.connect(verificar)
    temporizador.start()
    return temporizador.stop


def abrir_receita_com_monitoramento(janela_pai, endereco):
    """Abre a Receita no navegador e começa a observar a pasta Downloads."""
    arquivos_antes = listar_pdfs_downloads()

    abriu = webbrowser.open(endereco)
    if not abriu:
        aviso(
            janela_pai,
            "Navegador",
            "Não consegui solicitar a abertura do navegador. "
            "Confira o navegador padrão do Windows.",
        )
        return

    informacao(
        janela_pai,
        "Aguardando a certidão",
        "A Receita Federal será aberta no navegador.\n\n"
        "Preencha os dados e emita a certidão manualmente. "
        "Depois, baixe o PDF para a pasta Downloads.\n\n"
        "O sistema ficará aguardando por até 10 minutos. "
        "Durante esse período, baixe somente a certidão desejada.",
    )

    iniciar_monitoramento_download(
        janela_pai,
        arquivos_antes,
        lambda caminho: cadastrar_pdf_receita(caminho, janela_pai),
        lambda: informacao(
            janela_pai,
            "Download não encontrado",
            "Não detectei um PDF novo na pasta Downloads em 10 minutos.\n\n"
            "Você pode tentar novamente ou usar o cadastro manual.",
        ),
    )


def cadastrar_pdf_receita(caminho_pdf, janela_pai):
    """Lê o PDF baixado da Receita e registra cliente, certidão e arquivo."""
    caminho_pdf = Path(caminho_pdf)

    if not caminho_pdf.is_file():
        aviso(
            janela_pai,
            "PDF não encontrado",
            "O arquivo baixado não está mais disponível na pasta Downloads.",
        )
        return

    texto = extrair_texto_pdf(caminho_pdf)

    if texto is None:
        aviso(
            janela_pai,
            "Biblioteca ausente",
            "Para ler o PDF automaticamente, instale a biblioteca pypdf:\n\n"
            "python -m pip install pypdf",
        )
        return

    if not texto.strip():
        aviso(
            janela_pai,
            "PDF sem texto",
            "Não consegui extrair texto deste PDF. "
            "Ele pode ser digitalizado ou protegido.\n\n"
            "Faça o cadastro manual usando 'Cadastrar certidão'.",
        )
        return

    cnpjs, cpfs = extrair_documentos(texto)

    # A certidão da Receita deve conter um único documento principal.
    # Se o texto trouxer ambos, priorizamos o CNPJ, como no cadastro manual.
    if cnpjs:
        pessoa = "PJ"
        documento = limpar_cnpj(cnpjs[0], 14)
        documento_valido = validar_cnpj(documento)
    elif cpfs:
        pessoa = "PF"
        documento = somente_numeros(cpfs[0], 11)
        documento_valido = validar_cpf(documento)
    else:
        pessoa = ""
        documento = ""
        documento_valido = False

    nome = extrair_nome_empresa(texto)
    emissao, validade = extrair_datas_certidao(texto)
    tipo = sugerir_tipo_certidao(texto)

    dados_completos = (
        documento_valido
        and nome
        and emissao
        and validade
        and tipo
        and ler_data(emissao) is not None
        and ler_data(validade) is not None
    )

    if not dados_completos:
        aviso(
            janela_pai,
            "Confira os dados manualmente",
            "O PDF foi encontrado, mas não consegui identificar com segurança "
            "todos os dados necessários (documento, nome, tipo e datas).\n\n"
            "O arquivo continua em Downloads. Use o cadastro manual para "
            "selecioná-lo e conferir as informações.",
        )
        return

    chave_documento = "cnpj" if pessoa == "PJ" else "cpf"
    cliente_existente = None

    for cliente in dados["empresas"]:
        if not isinstance(cliente, dict):
            continue

        tipo_cliente = cliente.get(
            "tipo", "PJ" if cliente.get("cnpj") else "PF"
        )
        if tipo_cliente != pessoa:
            continue

        documento_cliente = (
            limpar_cnpj(cliente.get("cnpj", ""), 14)
            if pessoa == "PJ"
            else somente_numeros(cliente.get("cpf", ""), 11)
        )
        if documento_cliente == documento:
            cliente_existente = cliente
            break

    # Não cadastra novamente a mesma certidão.
    for certidao in dados["certidoes"]:
        if not isinstance(certidao, dict):
            continue

        documento_certidao = (
            limpar_cnpj(certidao.get("cnpj", ""), 14)
            if pessoa == "PJ"
            else somente_numeros(certidao.get("cpf", ""), 11)
        )

        if (
            documento_certidao == documento
            and certidao.get("tipo") == tipo
            and certidao.get("emissao") == emissao
            and certidao.get("validade") == validade
        ):
            informacao(
                janela_pai,
                "Certidão já cadastrada",
                "Essa certidão já está registrada no sistema.",
            )
            return

    try:
        destino = copiar_pdf_para_pasta(caminho_pdf)
    except OSError as erro:
        erro_msg(
            janela_pai,
            "Erro ao copiar PDF",
            f"Não foi possível copiar o arquivo para documentos_pdf.\n\n{erro}",
        )
        return

    novo_cliente = None
    nome_final = nome

    if cliente_existente is None:
        novo_cliente = {
            "tipo": pessoa,
            "nome": nome,
            chave_documento: (
                formatar_cnpj(documento)
                if pessoa == "PJ"
                else formatar_cpf(documento)
            ),
        }
        dados["empresas"].append(novo_cliente)
    else:
        nome_final = cliente_existente.get("nome") or nome

    nova_certidao = {
        "empresa": nome_final,
        "tipo": tipo,
        "emissao": emissao,
        "validade": validade,
        "arquivo_pdf": str(destino.resolve()),
    }

    if pessoa == "PJ":
        nova_certidao["cnpj"] = documento
    else:
        nova_certidao["cpf"] = formatar_cpf(documento)
        nova_certidao["cnpj"] = ""

    dados["certidoes"].append(nova_certidao)

    try:
        salvar_dados()
    except (OSError, TypeError, ValueError) as erro:
        dados["certidoes"].remove(nova_certidao)
        if novo_cliente is not None:
            dados["empresas"].remove(novo_cliente)
        try:
            destino.unlink(missing_ok=True)
        except OSError:
            pass

        erro_msg(
            janela_pai,
            "Erro ao salvar",
            f"Não foi possível salvar os dados.\n\n{erro}",
        )
        return

    informacao(
        janela_pai,
        "Certidão cadastrada",
        "A certidão foi cadastrada automaticamente!\n\n"
        f"Cliente: {nome_final}\n"
        f"Tipo: {tipo}\n"
        f"Emissão: {emissao}\n"
        f"Validade: {validade}\n\n"
        f"PDF copiado para: {destino.name}",
    )

    # A listagem é aberta pelo botão "Certidões cadastradas" na interface.
    # Não chamamos listar_certidoes() aqui porque essa função não existe
    # neste arquivo e a interface recebe a listagem por um callback.


def extrair_texto_pdf(caminho):
    """Extrai texto de PDFs textuais. Não faz OCR de páginas digitalizadas."""
    if PdfReader is None:
        return None
    try:
        leitor = PdfReader(str(caminho))
        return "\n".join(pagina.extract_text() or "" for pagina in leitor.pages).strip()
    except Exception as erro:
        print(f"Erro ao ler o PDF: {erro!r}")
        return ""


def extrair_nome_empresa(texto):
    """Sugere o nome lendo 'Razão Social', 'Nome empresarial' ou 'Nome:'."""
    for rotulo in (r"raz[ãa]o\s+social", r"nome\s+empresarial", r"nome"):
        resultado = re.search(
            r"\b" + rotulo + r"\s*:\s*([^\r\n]+)",
            texto,
            re.IGNORECASE,
        )
        if resultado:
            # Corta se o CNPJ/CPF vier na mesma linha, depois do nome
            nome = re.split(
                r"\s+(?:CNPJ|CPF|Inscri)", resultado.group(1),
                maxsplit=1, flags=re.IGNORECASE,
            )[0].strip()
            if nome:
                return nome

    return None


def extrair_documentos(texto):
    """Acha CNPJs e CPFs válidos (dígitos verificadores) no texto, na ordem em que aparecem."""
    padrao = re.compile(
        r"(?<!\d)(?:[0-9A-Z]{2}\.?[0-9A-Z]{3}\.?[0-9A-Z]{3}/?[0-9A-Z]{4}-?\d{2}"
        r"|\d{3}\.?\d{3}\.?\d{3}-?\d{2})(?!\d)",
        re.IGNORECASE,
    )
    cnpjs, cpfs = [], []
    for achado in padrao.finditer(texto or ""):
        doc = re.sub(r"[^0-9A-Za-z]", "", achado.group()).upper()
        if len(doc) == 14 and validar_cnpj(doc) and doc not in cnpjs:
            cnpjs.append(doc)
        elif len(doc) == 11 and validar_cpf(doc) and doc not in cpfs:
            cpfs.append(doc)
    return cnpjs, cpfs


def extrair_datas_certidao(texto):
    """Sugere emissão e validade pelas palavras-chave; sem elas, usa a primeira e a última data."""
    def achar(padrao):
        for achado in re.finditer(padrao, texto or "", re.IGNORECASE):
            if ler_data(achado.group(1)):
                return achado.group(1)
        return ""

    emissao = achar(r"(?:emiss[ãa]o|emitid[ao]|expedi[çc][ãa]o)[^/]{0,60}?(\d{2}/\d{2}/\d{4})")
    validade = achar(r"(?:validade|v[áa]lida\s+at[ée]|vencimento)[^/]{0,60}?(\d{2}/\d{2}/\d{4})")

    if not emissao or not validade:
        datas = [
            d for d in re.findall(r"\b\d{2}/\d{2}/\d{4}\b", texto or "")
            if ler_data(d)
        ]
        if not emissao and datas and datas[0] != validade:
            emissao = datas[0]
        if not validade and len(datas) > 1 and datas[-1] != emissao:
            validade = datas[-1]

    return emissao, validade


def sugerir_tipo_certidao(texto):
    """Identifica o tipo da certidão por palavras encontradas no PDF.

    Retorna o rótulo usado nas telas ou None quando não há evidência suficiente.
    """
    texto_normalizado = (texto or "").casefold()

    # Prioriza termos mais específicos para reduzir classificações erradas.
    for codigo, termos in TERMOS_TIPO_CERTIDAO:
        if any(termo.casefold() in texto_normalizado for termo in termos):
            for codigo_portal, rotulo, _url in PORTAIS:
                if codigo_portal == codigo:
                    return rotulo
                
    return None


def atualizar_pdfs(janela_pai, atualizar_tabela):
    """Lê todos os PDFs de documentos_pdf e cadastra os reconhecidos."""

    if PdfReader is None:
        aviso(
            janela_pai,
            "Biblioteca ausente",
            "Para ler PDFs automaticamente, instale a biblioteca pypdf:\n\n"
            "python -m pip install pypdf"
        )
        return

    try:
        PASTA_PDFS.mkdir(parents=True, exist_ok=True)
        arquivos = sorted(
            PASTA_PDFS.glob("*.pdf"),
            key=lambda arquivo: arquivo.name.casefold()
        )
    except OSError as erro:
        erro_msg(
            janela_pai,
            "Erro ao acessar a pasta",
            f"Não foi possível acessar documentos_pdf.\n\n{erro}"
        )
        return

    if not arquivos:
        informacao(
            janela_pai,
            "Nenhum PDF encontrado",
            "A pasta documentos_pdf está vazia."
        )
        return

    cadastradas = 0
    ja_cadastradas = 0
    nao_reconhecidas = 0
    erros = 0

    certidoes_adicionadas = []
    clientes_adicionados = []

    for caminho_pdf in arquivos:
        try:
            texto = extrair_texto_pdf(caminho_pdf)

            if texto is None or not texto.strip():
                nao_reconhecidas += 1
                continue

            # 1. Identificar CPF ou CNPJ.
            cnpjs, cpfs = extrair_documentos(texto)

            if cnpjs:
                pessoa = "PJ"
                documento = limpar_cnpj(cnpjs[0], 14)
                documento_valido = validar_cnpj(documento)

            elif cpfs:
                pessoa = "PF"
                documento = somente_numeros(cpfs[0], 11)
                documento_valido = validar_cpf(documento)

            else:
                nao_reconhecidas += 1
                continue

            if not documento_valido:
                nao_reconhecidas += 1
                continue

            # 2. Identificar nome, datas e tipo da certidão.
            nome = extrair_nome_empresa(texto)
            emissao, validade = extrair_datas_certidao(texto)
            tipo_certidao = sugerir_tipo_certidao(texto)

            data_emissao = ler_data(emissao)
            data_validade = ler_data(validade)

            if (
                not tipo_certidao
                or data_emissao is None
                or data_validade is None
                or data_validade < data_emissao
            ):
                nao_reconhecidas += 1
                continue

            # 3. Procurar o cliente pelo documento.
            cliente_existente = None

            for cliente in dados["empresas"]:
                tipo_cliente = cliente.get(
                    "tipo",
                    "PJ" if cliente.get("cnpj") else "PF"
                )

                if tipo_cliente != pessoa:
                    continue

                if pessoa == "PJ":
                    documento_cliente = limpar_cnpj(
                        cliente.get("cnpj", ""),
                        14
                    )
                else:
                    documento_cliente = somente_numeros(
                        cliente.get("cpf", ""),
                        11
                    )

                if documento_cliente == documento:
                    cliente_existente = cliente
                    break

            # Sem cliente cadastrado, precisamos ter um nome confiável.
            if cliente_existente is None and not nome:
                nao_reconhecidas += 1
                continue

            # 4. Verificar se a certidão já existe.
            duplicada = False

            for certidao in dados["certidoes"]:
                if pessoa == "PJ":
                    documento_certidao = limpar_cnpj(
                        certidao.get("cnpj", ""),
                        14
                    )
                else:
                    documento_certidao = somente_numeros(
                        certidao.get("cpf", ""),
                        11
                    )

                if (
                    documento_certidao == documento
                    and certidao.get("tipo") == tipo_certidao
                    and certidao.get("emissao") == emissao
                    and certidao.get("validade") == validade
                ):
                    duplicada = True
                    break

            if duplicada:
                ja_cadastradas += 1
                continue

            # 5. Criar cliente se ele ainda não estiver cadastrado.
            if cliente_existente is None:
                chave_documento = (
                    "cnpj" if pessoa == "PJ" else "cpf"
                )

                novo_cliente = {
                    "tipo": pessoa,
                    "nome": nome,
                    "nome_fantasia": "",
                    "email": "",
                    "telefone": "",
                    "endereco": "",
                    "observacoes": "",
                    "data_cadastro": datetime.now().strftime(
                        "%d/%m/%Y"
                    ),
                    chave_documento: (
                        formatar_cnpj(documento)
                        if pessoa == "PJ"
                        else formatar_cpf(documento)
                    )
                }

                nome_final = nome
            else:
                novo_cliente = None
                nome_final = cliente_existente.get("nome") or nome

            # 6. Registrar a certidão usando o PDF que já existe.
            nova_certidao = {
                "empresa": nome_final,
                "tipo": tipo_certidao,
                "emissao": emissao,
                "validade": validade,
                "arquivo_pdf": str(caminho_pdf.resolve())
            }

            if pessoa == "PJ":
                nova_certidao["cnpj"] = documento
                nova_certidao["cpf"] = ""
            else:
                nova_certidao["cpf"] = formatar_cpf(documento)
                nova_certidao["cnpj"] = ""

            # Adicionamos os registros à memória.
            # O salvamento no JSON será feito uma única vez no final.
            if novo_cliente is not None:
                dados["empresas"].append(novo_cliente)
                clientes_adicionados.append(novo_cliente)

            dados["certidoes"].append(nova_certidao)
            certidoes_adicionadas.append(nova_certidao)

            cadastradas += 1

        except Exception as erro:
            erros += 1
            print(
                f"Erro ao processar {caminho_pdf.name}: {erro!r}"
            )

    # 7. Salvar tudo de uma vez.
    if certidoes_adicionadas:
        try:
            salvar_dados()

        except (OSError, TypeError, ValueError) as erro:
            # Se o salvamento falhar, desfaz os registros feitos em memória.
            for certidao in certidoes_adicionadas:
                dados["certidoes"].remove(certidao)

            for cliente in clientes_adicionados:
                dados["empresas"].remove(cliente)

            erro_msg(
                janela_pai,
                "Erro ao salvar",
                "Não foi possível salvar as certidões importadas.\n\n"
                f"Os registros adicionados foram desfeitos.\n\n{erro}"
            )
            return

        # Atualiza a tabela depois de salvar.
        atualizar_tabela()

    # 8. Mostrar um único resumo.
    informacao(
        janela_pai,
        "Leitura de PDFs concluída",
        (
            f"Arquivos encontrados: {len(arquivos)}\n\n"
            f"Certidões cadastradas: {cadastradas}\n"
            f"Já cadastradas: {ja_cadastradas}\n"
            f"Não reconhecidas: {nao_reconhecidas}\n"
            f"Erros: {erros}\n\n"
            "Os arquivos PDF originais foram preservados."
        )
    )


def acessar_sites():
    dialogo = nova_janela("sites", "Portais oficiais", 500, 300)
    layout = QVBoxLayout(dialogo)

    layout.addWidget(criar_titulo("PORTAIS OFICIAIS"))

    seletor = QComboBox()

    for codigo, rotulo, endereco in PORTAIS:
        seletor.addItem(rotulo, endereco)

    layout.addWidget(seletor)

    botao = QPushButton("Acessar portal")
    layout.addWidget(botao)

    def abrir_portal():
        endereco = seletor.currentData()

        if not endereco:
            aviso(dialogo, "Atenção", "Selecione um portal.")
            return

        if "receitafederal" in endereco:
            abrir_receita_com_monitoramento(dialogo, endereco)
        else:
            webbrowser.open(endereco)

    botao.clicked.connect(abrir_portal)

    botao_emissao = QPushButton("Receita Federal — emissão individual (teste)")
    botao_emissao.clicked.connect(lambda: abrir_emissao_federal(dialogo, PASTA_PDFS))
    layout.addWidget(botao_emissao)

    dialogo.exec()



def ver_certidoes():
    dialogo = nova_janela(
        "certidoes", "Certidões cadastradas", 950, 450
    )

    layout = QVBoxLayout(dialogo)
    layout.addWidget(criar_titulo("CERTIDÕES CADASTRADAS"))

    tabela = criar_tabela(
        [
            "Cliente",
            "Documento",
            "Tipo",
            "Emissão",
            "Validade",
            "Situação",
            "PDF"
        ],
        [180, 150, 160, 100, 100, 110, 150]
    )

    layout.addWidget(tabela)

    # ========================================================
    # ATUALIZAR TABELA
    # ========================================================

    def atualizar_tabela():
        tabela.setRowCount(0)

        for indice, certidao in enumerate(dados["certidoes"]):
            campos = campos_certidao(certidao)

            documento = (
                certidao.get("cnpj", "")
                or certidao.get("cpf", "")
                or "Não informado"
            )

            situacao, dias = prazo_certidao(campos["validade"])

            nome_pdf = (
                Path(campos["arquivo_pdf"]).name
                if campos["arquivo_pdf"]
                else "Sem PDF"
            )

            linha = tabela.rowCount()
            tabela.insertRow(linha)

            valores = [
                campos["empresa"],
                documento,
                campos["tipo"],
                campos["emissao"],
                campos["validade"],
                situacao,
                nome_pdf
            ]

            for coluna, valor in enumerate(valores):
                tabela.setItem(
                    linha,
                    coluna,
                    criar_item(str(valor))
                )

            # Guarda o caminho do PDF.
            tabela.item(linha, 0).setData(
                Qt.ItemDataRole.UserRole,
                campos["arquivo_pdf"]
            )

            # Guarda o índice da certidão.
            tabela.item(linha, 0).setData(
                Qt.ItemDataRole.UserRole + 1,
                indice
            )

    # ========================================================
    # ABRIR PDF COM DOIS CLIQUES
    # ========================================================

    def abrir_pdf_linha(linha, coluna):
        item = tabela.item(linha, 0)

        if item is None:
            return

        caminho = item.data(Qt.ItemDataRole.UserRole)

        if caminho and Path(caminho).is_file():
            abrir_pdf_no_windows(caminho, dialogo)
        else:
            aviso(
                dialogo,
                "PDF não encontrado",
                "Esta certidão não possui um PDF acessível."
            )

    # Conecta o duplo clique uma única vez.
    tabela.cellDoubleClicked.connect(abrir_pdf_linha)

    # ========================================================
    # EXCLUIR CERTIDÃO
    # ========================================================

    # Botões da janela
    botoes = QHBoxLayout()

    botao_atualizar = QPushButton("Atualizar e ler PDFs")
    botao_excluir = QPushButton("Excluir certidão")

    botoes.addWidget(botao_atualizar)
    botoes.addWidget(botao_excluir)

    layout.addLayout(botoes)

    def excluir_certidao():
        linha = tabela.currentRow()

        if linha < 0:
            aviso(
                dialogo,
                "Nenhuma certidão selecionada",
                "Selecione uma certidão na tabela antes de excluir."
            )
            return

        item = tabela.item(linha, 0)

        if item is None:
            return

        indice = item.data(
            Qt.ItemDataRole.UserRole + 1
        )

        if indice is None or indice >= len(dados["certidoes"]):
            erro_msg(
                dialogo,
                "Erro",
                "Não foi possível identificar a certidão selecionada."
            )
            return

        certidao = dados["certidoes"][indice]

        resposta = QMessageBox.question(
            dialogo,
            "Confirmar exclusão",
            (
                "Deseja realmente excluir esta certidão?\n\n"
                f"Cliente: {certidao.get('empresa', 'Não informado')}\n"
                f"Tipo: {certidao.get('tipo', 'Não informado')}\n\n"
                "O arquivo PDF não será apagado."
            ),
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if resposta != QMessageBox.StandardButton.Yes:
            return

        # Guarda a certidão para restaurar em caso de erro.
        certidao_removida = dados["certidoes"].pop(indice)

        try:
            salvar_dados()

        except (OSError, TypeError, ValueError) as erro:
            dados["certidoes"].insert(
                indice,
                certidao_removida
            )

            erro_msg(
                dialogo,
                "Erro ao excluir",
                f"Não foi possível excluir a certidão.\n\n{erro}"
            )
            return

        atualizar_tabela()

        informacao(
            dialogo,
            "Exclusão concluída",
            "A certidão foi excluída com sucesso."
        )

    botao_excluir.clicked.connect(excluir_certidao)

    botao_atualizar.clicked.connect(
        lambda: atualizar_pdfs(dialogo, atualizar_tabela)
    )

    # ========================================================
    # FINALIZAÇÃO
    # ========================================================

    atualizar_tabela()

    # Abre a janela somente uma vez.
    dialogo.exec()         


def importar_pdf():
    caminho, _ = QFileDialog.getOpenFileName(
        janela,
        "Selecionar certidão em PDF",
        str(PASTA_DOWNLOADS),
        "Arquivos PDF (*.pdf)"
    )

    if caminho:
        cadastrar_pdf_receita(caminho, janela)



def abrir_clientes():
    dialogo = nova_janela(
        "clientes",
        "Clientes cadastrados",
        850,
        500
    )

    layout = QVBoxLayout(dialogo)

    layout.addWidget(criar_titulo("CLIENTES CADASTRADOS"))

    # Campo de pesquisa
    campo_pesquisa = QLineEdit()
    campo_pesquisa.setPlaceholderText(
        "Pesquisar por nome ou CPF/CNPJ..."
    )
    layout.addWidget(campo_pesquisa)

    # Tabela
    tabela = criar_tabela(
        ["Tipo", "Nome", "CPF / CNPJ"],
        [100, 350, 250]
    )

    layout.addWidget(tabela)

    # Atualiza a tabela
    def atualizar_tabela():
        tabela.setRowCount(0)

        pesquisa = campo_pesquisa.text().strip().lower()

        for cliente in dados["empresas"]:
            tipo = cliente.get(
                "tipo",
                "PJ" if cliente.get("cnpj") else "PF"
            )

            nome = cliente.get("nome", "Não informado")

            documento = (
                cliente.get("cnpj", "")
                if tipo == "PJ"
                else cliente.get("cpf", "")
            )

            texto = f"{nome} {documento}".lower()

            if pesquisa and pesquisa not in texto:
                continue

            linha = tabela.rowCount()
            tabela.insertRow(linha)

            tabela.setItem(linha, 0, criar_item(tipo))
            tabela.setItem(linha, 1, criar_item(nome))
            tabela.setItem(linha, 2, criar_item(documento))

    # Pesquisa automática
    campo_pesquisa.textChanged.connect(atualizar_tabela)

    # Botões
    botoes = QHBoxLayout()

    botao_cadastrar = QPushButton("Cadastrar cliente")

    botoes.addWidget(botao_cadastrar)

    layout.addLayout(botoes)

    # Abre o formulário de cadastro
    def abrir_cadastro():
        cadastrar_cliente()
        atualizar_tabela()

    botao_cadastrar.clicked.connect(abrir_cadastro)

    atualizar_tabela()

    dialogo.exec()

def cadastrar_cliente():

    dialogo = nova_janela(
        "cadastrar_cliente",
        "Cadastrar cliente",
        500,
        650
    )

    layout = QVBoxLayout(dialogo)

    layout.addWidget(criar_titulo("CADASTRAR CLIENTE"))

    # Tipo de cliente
    layout.addWidget(QLabel("Tipo de cliente:"))

    combo_tipo = QComboBox()
    combo_tipo.addItem("Pessoa Jurídica (PJ)", "PJ")
    combo_tipo.addItem("Pessoa Física (PF)", "PF")

    layout.addWidget(combo_tipo)

    # Nome ou razão social
    layout.addWidget(QLabel("Nome / Razão social:"))

    campo_nome = QLineEdit()
    campo_nome.setPlaceholderText("Digite o nome do cliente")

    layout.addWidget(campo_nome)

    # Nome fantasia
    layout.addWidget(QLabel("Nome fantasia:"))

    campo_fantasia = QLineEdit()
    campo_fantasia.setPlaceholderText("Opcional")

    layout.addWidget(campo_fantasia)

    # CPF ou CNPJ
    rotulo_documento = QLabel("CNPJ:")

    layout.addWidget(rotulo_documento)

    campo_documento = QLineEdit()
    campo_documento.setPlaceholderText("Digite o CNPJ")

    layout.addWidget(campo_documento)

    # E-mail
    layout.addWidget(QLabel("E-mail:"))

    campo_email = QLineEdit()
    campo_email.setPlaceholderText("Opcional")

    layout.addWidget(campo_email)

    # Telefone
    layout.addWidget(QLabel("Telefone:"))

    campo_telefone = QLineEdit()
    campo_telefone.setPlaceholderText("Opcional")

    layout.addWidget(campo_telefone)

    # Endereço
    layout.addWidget(QLabel("Endereço:"))

    campo_endereco = QLineEdit()
    campo_endereco.setPlaceholderText("Opcional")

    layout.addWidget(campo_endereco)

    # Observações
    layout.addWidget(QLabel("Observações:"))

    campo_observacoes = QLineEdit()
    campo_observacoes.setPlaceholderText("Opcional")

    layout.addWidget(campo_observacoes)

    # Altera o campo conforme o tipo de cliente
    def atualizar_tipo():
        tipo = combo_tipo.currentData()

        campo_documento.clear()

        if tipo == "PJ":
            rotulo_documento.setText("CNPJ:")
            campo_documento.setPlaceholderText("Digite o CNPJ")
        else:
            rotulo_documento.setText("CPF:")
            campo_documento.setPlaceholderText("Digite o CPF")

    combo_tipo.currentIndexChanged.connect(atualizar_tipo)

    # Formata o CPF ou CNPJ quando o usuário termina de digitar
    def formatar_documento_campo():

        if combo_tipo.currentData() == "PJ":
            campo_documento.setText(
                formatar_cnpj(campo_documento.text())
            )
        else:
            campo_documento.setText(
                formatar_cpf(campo_documento.text())
            )

    campo_documento.editingFinished.connect(
        formatar_documento_campo
    )

    # Botões
    botoes = QHBoxLayout()

    botao_salvar = QPushButton("Salvar cliente")
    botao_cancelar = QPushButton("Cancelar")

    botoes.addWidget(botao_salvar)
    botoes.addWidget(botao_cancelar)

    layout.addLayout(botoes)

    # Salvar cadastro
    def salvar_cliente():

        tipo = combo_tipo.currentData()

        nome = campo_nome.text().strip()
        documento_digitado = campo_documento.text().strip()

        if not nome:
            aviso(
                dialogo,
                "Cadastro",
                "Digite o nome do cliente."
            )
            campo_nome.setFocus()
            return

        if tipo == "PJ":
            documento = limpar_cnpj(documento_digitado)

            if not validar_cnpj(documento):
                aviso(
                    dialogo,
                    "CNPJ inválido",
                    "Confira o CNPJ informado."
                )
                campo_documento.setFocus()
                return

        else:
            documento = somente_numeros(documento_digitado, 11)

            if not validar_cpf(documento):
                aviso(
                    dialogo,
                    "CPF inválido",
                    "Confira o CPF informado."
                )
                campo_documento.setFocus()
                return

        # Verifica se já existe outro cliente com o documento
        for cliente in dados["empresas"]:

            tipo_existente = cliente.get(
                "tipo",
                "PJ" if cliente.get("cnpj") else "PF"
            )

            if tipo_existente != tipo:
                continue

            if tipo == "PJ":
                documento_existente = limpar_cnpj(
                    cliente.get("cnpj", "")
                )
            else:
                documento_existente = somente_numeros(
                    cliente.get("cpf", ""),
                    11
                )

            if documento_existente == documento:
                aviso(
                    dialogo,
                    "Cliente já cadastrado",
                    "Já existe um cliente com esse CPF ou CNPJ."
                )
                campo_documento.setFocus()
                return

        # Monta o cadastro
        novo_cliente = {
            "tipo": tipo,
            "nome": nome,
            "nome_fantasia": campo_fantasia.text().strip(),
            "email": campo_email.text().strip(),
            "telefone": campo_telefone.text().strip(),
            "endereco": campo_endereco.text().strip(),
            "observacoes": campo_observacoes.text().strip(),
            "data_cadastro": datetime.now().strftime("%d/%m/%Y")
        }

        if tipo == "PJ":
            novo_cliente["cnpj"] = documento
        else:
            novo_cliente["cpf"] = documento

        # Salva no sistema
        dados["empresas"].append(novo_cliente)

        try:
            salvar_dados()
        except OSError as erro:
            dados["empresas"].pop()

            erro_msg(
                dialogo,
                "Erro ao salvar",
                f"Não foi possível salvar o cliente:\n{erro}"
            )
            return

        informacao(dialogo, "Cadastro concluído", "Cliente salvo com sucesso!")
        dialogo.accept()

    botao_salvar.clicked.connect(salvar_cliente)
    botao_cancelar.clicked.connect(dialogo.reject)

    dialogo.exec()


def cadastrar_certidao():
    dialogo = nova_janela(
        "cadastrar_certidao",
        "Cadastrar cliente e certidão",
        550,
        750
    )

    layout = QVBoxLayout(dialogo)

    layout.addWidget(
        criar_titulo("CADASTRAR CLIENTE E CERTIDÃO")
    )

    # ========================================================
    # 1. LOCALIZAR CLIENTE
    # ========================================================

    layout.addWidget(QLabel("Tipo de pessoa:"))

    combo_tipo = QComboBox()
    combo_tipo.addItem("Pessoa Jurídica (PJ)", "PJ")
    combo_tipo.addItem("Pessoa Física (PF)", "PF")
    layout.addWidget(combo_tipo)

    rotulo_documento = QLabel("CNPJ:")
    layout.addWidget(rotulo_documento)

    campo_documento = QLineEdit()
    campo_documento.setPlaceholderText("Digite o CNPJ")
    layout.addWidget(campo_documento)

    botao_localizar = QPushButton("Localizar cliente")
    layout.addWidget(botao_localizar)

    resultado_cliente = QLabel(
        "Informe o CPF ou CNPJ para localizar o cliente."
    )
    resultado_cliente.setWordWrap(True)
    layout.addWidget(resultado_cliente)

    estado_cliente = {
        "status": None,
        "cliente": None,
        "documento": ""
    }

    # ========================================================
    # 2. DADOS DO CLIENTE
    # ========================================================

    layout.addWidget(criar_titulo("DADOS DO CLIENTE", 12))

    layout.addWidget(QLabel("Nome / Razão social:"))
    campo_nome = QLineEdit()
    campo_nome.setPlaceholderText("Nome do cliente")
    layout.addWidget(campo_nome)

    layout.addWidget(QLabel("Nome fantasia:"))
    campo_fantasia = QLineEdit()
    campo_fantasia.setPlaceholderText("Opcional")
    layout.addWidget(campo_fantasia)

    layout.addWidget(QLabel("Telefone:"))
    campo_telefone = QLineEdit()
    campo_telefone.setPlaceholderText("(75) 99999-9999")
    adicionar_formatacao_automatica(
        campo_telefone,
        formatar_telefone
    )
    layout.addWidget(campo_telefone)

    layout.addWidget(QLabel("E-mail:"))
    campo_email = QLineEdit()
    campo_email.setPlaceholderText("Opcional")
    layout.addWidget(campo_email)

    layout.addWidget(QLabel("Endereço:"))
    campo_endereco = QLineEdit()
    campo_endereco.setPlaceholderText("Opcional")
    layout.addWidget(campo_endereco)

    layout.addWidget(QLabel("Observações:"))
    campo_observacoes = QLineEdit()
    campo_observacoes.setPlaceholderText("Opcional")
    layout.addWidget(campo_observacoes)

    # ========================================================
    # 3. DADOS DA CERTIDÃO
    # ========================================================

    layout.addWidget(criar_titulo("DADOS DA CERTIDÃO", 12))

    layout.addWidget(QLabel("Tipo de certidão:"))

    seletor_tipo = QComboBox()
    seletor_tipo.addItems(ROTULOS_TIPOS)
    layout.addWidget(seletor_tipo)

    layout.addWidget(QLabel("Data de emissão:"))

    campo_emissao = QLineEdit()
    campo_emissao.setPlaceholderText("dd/mm/aaaa")
    adicionar_formatacao_automatica(
        campo_emissao,
        formatar_data
    )
    layout.addWidget(campo_emissao)

    layout.addWidget(QLabel("Data de validade:"))

    campo_validade = QLineEdit()
    campo_validade.setPlaceholderText("dd/mm/aaaa")
    adicionar_formatacao_automatica(
        campo_validade,
        formatar_data
    )
    layout.addWidget(campo_validade)

    # PDF opcional

    arquivo_selecionado = {"caminho": ""}

    rotulo_pdf = QLabel("Nenhum PDF selecionado")
    layout.addWidget(rotulo_pdf)

    botao_pdf = QPushButton("Anexar PDF (opcional)")
    layout.addWidget(botao_pdf)

    def formatar_documento(texto):
        if combo_tipo.currentData() == "PJ":
            return formatar_cnpj(texto)

        return formatar_cpf(texto)            

    def selecionar_pdf():
        caminho, _ = QFileDialog.getOpenFileName(
            dialogo,
            "Selecionar PDF",
            str(PASTA_DOWNLOADS),
            "Arquivos PDF (*.pdf)"
        )

        if caminho:
            arquivo_selecionado["caminho"] = caminho
            rotulo_pdf.setText(Path(caminho).name)

    botao_pdf.clicked.connect(selecionar_pdf)

    # ========================================================
    # 4. LIMPAR E ATUALIZAR LOCALIZAÇÃO
    # ========================================================

    def limpar_localizacao():
        estado_cliente["status"] = None
        estado_cliente["cliente"] = None
        estado_cliente["documento"] = ""

        for campo in (
            campo_nome,
            campo_fantasia,
            campo_telefone,
            campo_email,
            campo_endereco,
            campo_observacoes
        ):
            campo.clear()
            campo.setReadOnly(False)

        resultado_cliente.setText(
            "Localize o cliente pelo CPF ou CNPJ."
        )

    def atualizar_tipo():
        tipo = combo_tipo.currentData()

        campo_documento.clear()

        if tipo == "PJ":
            rotulo_documento.setText("CNPJ:")
            campo_documento.setPlaceholderText("Digite o CNPJ")
        else:
            rotulo_documento.setText("CPF:")
            campo_documento.setPlaceholderText("Digite o CPF")

        limpar_localizacao()

    combo_tipo.currentIndexChanged.connect(atualizar_tipo)

    adicionar_formatacao_automatica(
        campo_documento,
        formatar_documento,
        permitir_letras=True
    )

    campo_documento.textEdited.connect(
        lambda _texto: limpar_localizacao()
    )

    # ========================================================
    # 5. LOCALIZAR CLIENTE PELO CPF OU CNPJ
    # ========================================================

    def localizar_cliente():
        tipo = combo_tipo.currentData()

        if tipo == "PJ":
            documento = limpar_cnpj(
                campo_documento.text(),
                14
            )
            valido = validar_cnpj(documento)
        else:
            documento = somente_numeros(
                campo_documento.text(),
                11
            )
            valido = validar_cpf(documento)

        if not valido:
            aviso(
                dialogo,
                "Documento inválido",
                "Confira o CPF ou CNPJ informado."
            )
            campo_documento.setFocus()
            return

        cliente_encontrado = None

        for cliente_item in dados["empresas"]:
            tipo_existente = cliente_item.get(
                "tipo",
                "PJ" if cliente_item.get("cnpj") else "PF"
            )

            if tipo_existente != tipo:
                continue

            if tipo == "PJ":
                documento_existente = limpar_cnpj(
                    cliente_item.get("cnpj", ""),
                    14
                )
            else:
                documento_existente = somente_numeros(
                    cliente_item.get("cpf", ""),
                    11
                )

            if documento_existente == documento:
                cliente_encontrado = cliente_item
                break

        estado_cliente["documento"] = documento

        if cliente_encontrado:
            estado_cliente["status"] = "existente"
            estado_cliente["cliente"] = cliente_encontrado

            campo_nome.setText(
                cliente_encontrado.get("nome", "")
            )
            campo_fantasia.setText(
                cliente_encontrado.get("nome_fantasia", "")
            )
            campo_telefone.setText(
                formatar_telefone(
                    cliente_encontrado.get("telefone", "")
                )
            )
            campo_email.setText(
                cliente_encontrado.get("email", "")
            )
            campo_endereco.setText(
                cliente_encontrado.get("endereco", "")
            )
            campo_observacoes.setText(
                cliente_encontrado.get("observacoes", "")
            )

            for campo in (
                campo_nome,
                campo_fantasia,
                campo_telefone,
                campo_email,
                campo_endereco,
                campo_observacoes
            ):
                campo.setReadOnly(True)

            resultado_cliente.setText(
                "CLIENTE ENCONTRADO!\n"
                "Os dados foram preenchidos automaticamente."
            )

        else:
            estado_cliente["status"] = "novo"
            estado_cliente["cliente"] = None

            resultado_cliente.setText(
                "CLIENTE NÃO CADASTRADO.\n"
                "Preencha os dados abaixo para cadastrá-lo."
            )

            campo_nome.setFocus()

    botao_localizar.clicked.connect(localizar_cliente)

    # ========================================================
    # 6. BOTÕES
    # ========================================================

    botoes = QHBoxLayout()

    botao_salvar = QPushButton(
        "Salvar cliente e certidão"
    )
    botao_cancelar = QPushButton("Cancelar")

    botoes.addWidget(botao_salvar)
    botoes.addWidget(botao_cancelar)

    layout.addLayout(botoes)

    # ========================================================
    # 7. SALVAR CLIENTE E CERTIDÃO
    # ========================================================

    def salvar_certidao():

        if estado_cliente["status"] is None:
            aviso(
                dialogo,
                "Localize o cliente",
                "Primeiro informe o CPF ou CNPJ e clique em "
                "'Localizar cliente'."
            )
            campo_documento.setFocus()
            return

        tipo = combo_tipo.currentData()
        documento = estado_cliente["documento"]

        nome = campo_nome.text().strip()

        if not nome:
            aviso(
                dialogo,
                "Nome obrigatório",
                "Informe o nome do cliente."
            )
            campo_nome.setFocus()
            return

        emissao = campo_emissao.text().strip()
        validade = campo_validade.text().strip()

        data_emissao = ler_data(emissao)
        data_validade = ler_data(validade)

        if data_emissao is None or data_validade is None:
            aviso(
                dialogo,
                "Datas inválidas",
                "Informe as datas no formato dd/mm/aaaa."
            )
            return

        if data_validade < data_emissao:
            aviso(
                dialogo,
                "Datas inválidas",
                "A validade não pode ser anterior à emissão."
            )
            return

        cliente = estado_cliente["cliente"]
        novo_cliente = None

        # Cria o cliente somente se ele ainda não existir.
        if estado_cliente["status"] == "novo":

            chave_documento = (
                "cnpj" if tipo == "PJ" else "cpf"
            )

            novo_cliente = {
                "tipo": tipo,
                "nome": nome,
                "nome_fantasia": campo_fantasia.text().strip(),
                "email": campo_email.text().strip(),
                "telefone": somente_numeros(
                    campo_telefone.text(),
                    11
                ),
                "endereco": campo_endereco.text().strip(),
                "observacoes": campo_observacoes.text().strip(),
                "data_cadastro": datetime.now().strftime(
                    "%d/%m/%Y"
                ),
                chave_documento: documento
            }

            cliente = novo_cliente

        elif estado_cliente["status"] != "existente":
            aviso(
                dialogo,
                "Cliente não localizado",
                "Localize o cliente novamente antes de salvar."
            )
            return

        # Verifica se a mesma certidão já existe.
        tipo_certidao = seletor_tipo.currentText()

        for certidao in dados["certidoes"]:

            if tipo == "PJ":
                documento_existente = limpar_cnpj(
                    certidao.get("cnpj", ""),
                    14
                )
            else:
                documento_existente = somente_numeros(
                    certidao.get("cpf", ""),
                    11
                )

            if (
                documento_existente == documento
                and certidao.get("tipo") == tipo_certidao
                and certidao.get("emissao") == emissao
                and certidao.get("validade") == validade
            ):
                aviso(
                    dialogo,
                    "Certidão já cadastrada",
                    "Essa certidão já está registrada para esse cliente."
                )
                return

        # Copia o PDF, se o usuário tiver selecionado um.
        destino = None

        if arquivo_selecionado["caminho"]:
            try:
                destino = copiar_pdf_para_pasta(
                    arquivo_selecionado["caminho"]
                )
            except OSError as erro:
                erro_msg(
                    dialogo,
                    "Erro ao anexar PDF",
                    str(erro)
                )
                return

        nova_certidao = {
            "empresa": cliente.get("nome", nome),
            "tipo": tipo_certidao,
            "emissao": emissao,
            "validade": validade,
            "arquivo_pdf": (
                str(destino.resolve()) if destino else ""
            )
        }

        if tipo == "PJ":
            nova_certidao["cnpj"] = documento
            nova_certidao["cpf"] = ""
        else:
            nova_certidao["cpf"] = documento
            nova_certidao["cnpj"] = ""

        # Adiciona os dados antes de salvar o JSON.
        if novo_cliente is not None:
            dados["empresas"].append(novo_cliente)

        dados["certidoes"].append(nova_certidao)

        try:
            salvar_dados()

        except (OSError, TypeError, ValueError) as erro:

            # Desfaz as alterações caso o salvamento falhe.
            dados["certidoes"].remove(nova_certidao)

            if novo_cliente is not None:
                dados["empresas"].remove(novo_cliente)

            if destino:
                try:
                    destino.unlink(missing_ok=True)
                except OSError:
                    pass

            erro_msg(
                dialogo,
                "Erro ao salvar",
                f"Não foi possível salvar os dados.\n\n{erro}"
            )
            return

        informacao(
            dialogo,
            "Cadastro concluído",
            "Cliente e certidão salvos com sucesso!"
        )

        dialogo.accept()

    # As conexões ficam dentro da função e depois da criação dos botões.
    botao_salvar.clicked.connect(salvar_certidao)
    botao_cancelar.clicked.connect(dialogo.reject)

    # Abre a janela somente depois de montar tudo.
    dialogo.exec()

def ao_login_sucesso(usuario, lembrar=None):
    global janela

    if lembrar is None:
        lembrar = True

    if lembrar:
        salvar_sessao(usuario)
    else:
        limpar_sessao()    

    janela = criar_janela(
        acessar_sites,
        ver_certidoes,
        importar_pdf,
        abrir_clientes,
        cadastrar_certidao,
        abrir_central_notas_fiscais,
        abrir_automacao_cnpjs,
        sair_conta,
        usuario
    )

    janela.show()


def sair_conta():
    global janela, tela_login_atual

    limpar_sessao()

    if janela is not None:
        janela.close()
        janela = None

    tela_login_atual = criar_tela_login(
        login_usuario,
        cadastrar_usuario,
        listar_perfis,
        login_perfil,
        ao_login_sucesso
    )

    tela_login_atual.show()


def iniciar_sistema():
    global tela_login_atual

    app = QApplication.instance()

    if app is None:
        app = QApplication(sys.argv)

    sessao = carregar_sessao()

    if sessao:
        try:
            usuario = obter_perfil_lembrado(
                sessao["email"],
                sessao["perfil_id"]
            )
        except (OSError, ValueError, KeyError, TypeError) as erro:
            print(f"Erro ao recuperar sessão: {erro}")
            usuario = None

        if usuario:
            ao_login_sucesso(usuario)
        else:
            limpar_sessao()

            tela_login_atual = criar_tela_login(
                login_usuario,
                cadastrar_usuario,
                listar_perfis,
                login_perfil,
                ao_login_sucesso
            )

            tela_login_atual.show()

    else:
        tela_login_atual = criar_tela_login(
            login_usuario,
            cadastrar_usuario,
            listar_perfis,
            login_perfil,
            ao_login_sucesso
        )

        tela_login_atual.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    iniciar_sistema()