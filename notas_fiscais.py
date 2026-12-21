import sys
import xml.etree.ElementTree as ET
import hashlib

from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QLineEdit,
    QFrame,
    QFileDialog,
    QMessageBox,
)


def nome_tag(elemento):
    """Retira o namespace do nome da tag XML."""
    return elemento.tag.split("}")[-1]


def buscar_caminho(elemento, *nomes):
    """Localiza um elemento seguindo uma sequência de tags."""

    atual = elemento

    for nome in nomes:

        if atual is None:
            return ""

        atual = next(
            (
                filho
                for filho in atual
                if nome_tag(filho) == nome
            ),
            None
        )

    if atual is None or atual.text is None:
        return ""

    return atual.text.strip()


def formatar_data_xml(data):
    """Converte a data do XML para dd/mm/aaaa."""

    if not data:
        return ""

    try:
        data = data[:10]
        ano, mes, dia = data.split("-")

        return f"{dia}/{mes}/{ano}"

    except ValueError:
        return data


def formatar_valor(valor):
    """Formata o valor para o padrão brasileiro."""

    try:
        numero = Decimal(valor or "0")

        return (
            f"{numero:,.2f}"
            .replace(",", "X")
            .replace(".", ",")
            .replace("X", ".")
        )

    except (InvalidOperation, ValueError):
        return "0,00"


def ler_xml_nfe(caminho):
    """Lê os principais dados de um XML de NF-e."""

    arvore = ET.parse(caminho)
    raiz = arvore.getroot()

    # Localiza o bloco principal da nota.
    inf_nfe = next(
        (
            elemento
            for elemento in raiz.iter()
            if nome_tag(elemento) == "infNFe"
        ),
        None
    )

    if inf_nfe is None:
        raise ValueError("Este arquivo não possui uma estrutura NF-e reconhecida.")

    ide = next(
        (
            elemento
            for elemento in inf_nfe
            if nome_tag(elemento) == "ide"
        ),
        None
    )

    emit = next(
        (
            elemento
            for elemento in inf_nfe
            if nome_tag(elemento) == "emit"
        ),
        None
    )

    dest = next(
        (
            elemento
            for elemento in inf_nfe
            if nome_tag(elemento) == "dest"
        ),
        None
    )

    total = next(
        (
            elemento
            for elemento in inf_nfe
            if nome_tag(elemento) == "total"
        ),
        None
    )

    if ide is None or emit is None:
        raise ValueError("O XML não contém os dados obrigatórios da NF-e.")

    # Dados da nota.
    numero = buscar_caminho(ide, "nNF")

    data_emissao = (
        buscar_caminho(ide, "dhEmi")
        or buscar_caminho(ide, "dEmi")
    )

    tipo_operacao = buscar_caminho(ide, "tpNF")

    # Emitente.
    nome_emitente = buscar_caminho(emit, "xNome")

    cnpj_emitente = (
        buscar_caminho(emit, "CNPJ")
        or buscar_caminho(emit, "CPF")
    )

    # Destinatário.
    nome_destinatario = buscar_caminho(dest, "xNome")

    cnpj_destinatario = (
        buscar_caminho(dest, "CNPJ")
        or buscar_caminho(dest, "CPF")
    )

    # Valor total.
    icms_total = next(
        (
            elemento
            for elemento in total.iter()
            if nome_tag(elemento) == "ICMSTot"
        ),
        None
    ) if total is not None else None

    valor = buscar_caminho(icms_total, "vNF")

    # Chave de acesso.
    chave = inf_nfe.attrib.get("Id", "")

    chave = chave.replace("NFe", "")

    if not chave:
        chave = hashlib.sha256(
            open(caminho, "rb").read()
        ).hexdigest()

    # Identificação da operação na NF-e.
    if tipo_operacao == "0":
        tipo = "Entrada"
    elif tipo_operacao == "1":
        tipo = "Saída"
    else:
        tipo = "Indefinido"

    data_formatada = formatar_data_xml(data_emissao)

    competencia = ""

    if data_emissao and len(data_emissao) >= 7:
        competencia = data_emissao[5:7] + "/" + data_emissao[:4]

    return {
        "chave": chave,
        "numero": numero,
        "emissao": data_formatada,
        "competencia": competencia,
        "tipo": tipo,
        "emitente": nome_emitente,
        "destinatario": nome_destinatario,
        "cnpj_emitente": cnpj_emitente,
        "cnpj_destinatario": cnpj_destinatario,
        "valor": formatar_valor(valor),
    }


def abrir_central_notas_fiscais(parent=None):

    # ==========================================
    # JANELA PRINCIPAL
    # ==========================================

    janela = QDialog(parent)

    janela.setWindowTitle("Central de Notas Fiscais")
    janela.resize(1100, 700)
    janela.setMinimumSize(850, 550)

    janela.setStyleSheet("""
        QDialog {
            background-color: #F3F5F8;
        }

        QLabel {
            color: #243247;
        }

        QPushButton {
            background-color: #243247;
            color: white;
            border: none;
            padding: 10px 18px;
            border-radius: 5px;
            font-weight: bold;
        }

        QPushButton:hover {
            background-color: #344B68;
        }

        QLineEdit {
            background-color: white;
            border: 1px solid #D0D7E2;
            border-radius: 5px;
            padding: 10px;
        }

        QTableWidget {
            background-color: white;
            border: 1px solid #D0D7E2;
            border-radius: 5px;
            gridline-color: #E5E9EF;
        }

        QHeaderView::section {
            background-color: #243247;
            color: white;
            padding: 9px;
            border: none;
            font-weight: bold;
        }
    """)

    layout = QVBoxLayout(janela)
    layout.setContentsMargins(25, 25, 25, 25)
    layout.setSpacing(18)

    # ==========================================
    # CABEÇALHO
    # ==========================================

    titulo = QLabel("CENTRAL DE NOTAS FISCAIS")

    titulo.setStyleSheet("""
        font-size: 22px;
        font-weight: bold;
        color: #243247;
    """)

    subtitulo = QLabel(
        "Importe, organize e consulte as notas fiscais dos seus clientes."
    )

    subtitulo.setStyleSheet("""
        font-size: 12px;
        color: #687589;
    """)

    layout.addWidget(titulo)
    layout.addWidget(subtitulo)

    # ==========================================
    # INDICADORES
    # ==========================================

    layout_indicadores = QHBoxLayout()

    indicadores = {}

    nomes_indicadores = [
        "TOTAL DE NOTAS",
        "ENTRADAS",
        "SAÍDAS",
        "SERVIÇOS",
    ]

    for nome in nomes_indicadores:

        quadro = QFrame()

        quadro.setStyleSheet("""
            QFrame {
                background-color: white;
                border: 1px solid #E0E5EC;
                border-radius: 7px;
            }
        """)

        layout_quadro = QVBoxLayout(quadro)

        rotulo = QLabel(nome)

        rotulo.setStyleSheet("""
            font-size: 10px;
            font-weight: bold;
            color: #687589;
            border: none;
        """)

        valor = QLabel("0")

        valor.setStyleSheet("""
            font-size: 24px;
            font-weight: bold;
            color: #243247;
            border: none;
        """)

        indicadores[nome] = valor

        layout_quadro.addWidget(rotulo)
        layout_quadro.addWidget(valor)

        layout_indicadores.addWidget(quadro)

    layout.addLayout(layout_indicadores)

    # ==========================================
    # BOTÃO IMPORTAR XML
    # ==========================================

    botao_importar = QPushButton("Importar XMLs")

    layout.addWidget(botao_importar)

    # ==========================================
    # PESQUISA
    # ==========================================

    campo_pesquisa = QLineEdit()

    campo_pesquisa.setPlaceholderText(
        "Pesquisar por cliente, CNPJ ou número da nota..."
    )

    layout.addWidget(campo_pesquisa)

    # ==========================================
    # TABELA
    # ==========================================

    tabela = QTableWidget()

    colunas = [
        "Emitente / Destinatário",
        "CNPJ",
        "Tipo",
        "Número",
        "Emissão",
        "Valor",
        "Competência",
    ]

    tabela.setColumnCount(len(colunas))
    tabela.setHorizontalHeaderLabels(colunas)
    tabela.setRowCount(0)

    tabela.setEditTriggers(
        QTableWidget.EditTrigger.NoEditTriggers
    )

    tabela.setSelectionBehavior(
        QTableWidget.SelectionBehavior.SelectRows
    )

    tabela.setSelectionMode(
        QTableWidget.SelectionMode.SingleSelection
    )

    tabela.verticalHeader().setVisible(False)

    tabela.horizontalHeader().setSectionResizeMode(
        QHeaderView.ResizeMode.Stretch
    )

    layout.addWidget(tabela)

    # ==========================================
    # MENSAGEM
    # ==========================================

    mensagem = QLabel(
        "Nenhuma nota fiscal importada."
    )

    mensagem.setAlignment(Qt.AlignmentFlag.AlignCenter)

    mensagem.setStyleSheet("""
        color: #8490A0;
        font-size: 12px;
        padding: 10px;
    """)

    layout.addWidget(mensagem)

    # ==========================================
    # CONTROLE DAS NOTAS
    # ==========================================

    notas_importadas = []
    chaves_importadas = set()

    def atualizar_indicadores():

        indicadores["TOTAL DE NOTAS"].setText(
            str(len(notas_importadas))
        )

        indicadores["ENTRADAS"].setText(
            str(sum(
                1 for nota in notas_importadas
                if nota["tipo"] == "Entrada"
            ))
        )

        indicadores["SAÍDAS"].setText(
            str(sum(
                1 for nota in notas_importadas
                if nota["tipo"] == "Saída"
            ))
        )

        indicadores["SERVIÇOS"].setText("0")

    # ==========================================
    # MOSTRAR NOTA NA TABELA
    # ==========================================

    def adicionar_nota_tabela(nota):

        linha = tabela.rowCount()

        tabela.insertRow(linha)

        cliente = (
            nota["emitente"]
            + " → "
            + nota["destinatario"]
        )

        cnpj = (
            nota["cnpj_emitente"]
            + " → "
            + nota["cnpj_destinatario"]
        )

        valores = [
            cliente,
            cnpj,
            nota["tipo"],
            nota["numero"],
            nota["emissao"],
            nota["valor"],
            nota["competencia"],
        ]

        for coluna, texto in enumerate(valores):

            item = QTableWidgetItem(texto)

            item.setFlags(
                item.flags()
                & ~Qt.ItemFlag.ItemIsEditable
            )

            tabela.setItem(linha, coluna, item)

    # ==========================================
    # IMPORTAR VÁRIOS XMLs
    # ==========================================

    def importar_xmls():

        caminhos, _ = QFileDialog.getOpenFileNames(
            janela,
            "Selecionar notas fiscais XML",
            "",
            "Arquivos XML (*.xml)"
        )

        if not caminhos:
            return

        quantidade_importada = 0
        quantidade_duplicada = 0
        erros = []

        for caminho in caminhos:

            try:

                nota = ler_xml_nfe(caminho)

                if nota["chave"] in chaves_importadas:

                    quantidade_duplicada += 1
                    continue

                chaves_importadas.add(nota["chave"])

                notas_importadas.append(nota)

                adicionar_nota_tabela(nota)

                quantidade_importada += 1

            except Exception as erro:

                erros.append(
                    f"{caminho.split('/')[-1]}: {erro}"
                )

        atualizar_indicadores()

        if notas_importadas:
            mensagem.setText(
                f"{len(notas_importadas)} nota(s) carregada(s) nesta sessão."
            )
        else:
            mensagem.setText(
                "Nenhuma nota fiscal importada."
            )

        resultado = (
            f"Importação concluída!\n\n"
            f"Importadas: {quantidade_importada}\n"
            f"Duplicadas: {quantidade_duplicada}\n"
            f"Com erro: {len(erros)}"
        )

        if erros:
            resultado += "\n\nPrimeiros erros:\n"
            resultado += "\n".join(erros[:5])

        QMessageBox.information(
            janela,
            "Resultado da importação",
            resultado
        )

    botao_importar.clicked.connect(importar_xmls)

    # ==========================================
    # PESQUISAR NA TABELA
    # ==========================================

    def pesquisar_notas(texto):

        texto = texto.strip().lower()

        for linha in range(tabela.rowCount()):

            encontrou = False

            for coluna in range(tabela.columnCount()):

                item = tabela.item(linha, coluna)

                if item and texto in item.text().lower():
                    encontrou = True
                    break

            tabela.setRowHidden(linha, not encontrou)

    campo_pesquisa.textChanged.connect(pesquisar_notas)

    # ==========================================
    # BOTÃO FECHAR
    # ==========================================

    layout_botoes = QHBoxLayout()
    layout_botoes.addStretch()

    botao_fechar = QPushButton("Fechar")
    botao_fechar.clicked.connect(janela.reject)

    layout_botoes.addWidget(botao_fechar)

    layout.addLayout(layout_botoes)

    janela.exec()


# ==========================================
# TESTE INDEPENDENTE
# ==========================================

if __name__ == "__main__":

    app = QApplication(sys.argv)

    abrir_central_notas_fiscais()

    sys.exit(0)
