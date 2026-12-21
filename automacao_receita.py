
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from pathlib import Path
from datetime import datetime


def salvar_pdf(pagina):

    print("\nPROCURANDO O BOTÃO DE DOWNLOAD...")

    # Procura qualquer link de download de PDF gerado pela Receita
    botao_download = pagina.locator(
        'a[download][href^="blob:"]'
    )

    botao_download.wait_for(
        state="visible",
        timeout=60000
    )

    # Captura o download ao clicar
    with pagina.expect_download(timeout=60000) as evento:
        botao_download.click()

    download = evento.value

    # Cria a pasta onde os PDFs serão guardados
    pasta = Path(__file__).resolve().parent / "documentos_pdf"
    pasta.mkdir(parents=True, exist_ok=True)

    # Usa o nome original fornecido pela Receita
    nome = Path(download.suggested_filename).name

    if not nome:
        nome = "certidao.pdf"

    destino = pasta / nome

    # Evita substituir documentos já existentes
    if destino.exists():
        horario = datetime.now().strftime("%Y%m%d_%H%M%S")
        destino = pasta / f"{destino.stem}_{horario}{destino.suffix}"

    # Salva o PDF
    download.save_as(str(destino))

    print("\nPDF SALVO COM SUCESSO!")
    print("Arquivo:", destino.resolve())

    return destino


def abrir_navegador():

    with sync_playwright() as playwright:

        # Abre o Microsoft Edge
        navegador = playwright.chromium.launch(
            channel="msedge",
            headless=False
        )

        contexto = navegador.new_context(
            accept_downloads=True
        )

        pagina = contexto.new_page()

        try:

            pagina.goto(
                "https://servicos.receitafederal.gov.br/servico/certidoes/",
                wait_until="domcontentloaded"
            )

            print("\nMICROSOFT EDGE ABERTO!")

            input(
                "\nNavegue até a tela de emissão da certidão. "
                "Quando estiver pronto, pressione ENTER aqui no terminal..."
            )

            # Procura o botão Emitir Certidão
            botao_emitir = pagina.get_by_role(
                "button",
                name="Emitir Certidão",
                exact=True
            )

            botao_emitir.wait_for(
                state="visible",
                timeout=30000
            )

            botao_emitir.click()

            # Aguarda o modal aparecer
            modal = pagina.locator("div.modal-footer")

            modal.wait_for(
                state="visible",
                timeout=30000
            )

            # Procura o botão Emitir Nova Certidão
            botao_nova = modal.locator(
                "button.br-button.primary.btn-acao"
            ).filter(
                has_text="Emitir Nova Certidão"
            )

            botao_nova.wait_for(
                state="visible",
                timeout=30000
            )

            resposta = input(
                "\nDeseja emitir uma nova certidão? (s/n): "
            )

            if resposta.lower().strip() == "s":

                botao_nova.click()

                print("\nAGUARDANDO A GERAÇÃO DA CERTIDÃO...")

                # Aguarda o link do PDF e salva o documento
                caminho_pdf = salvar_pdf(pagina)

                print("\nCAMINHO DO PDF:")
                print(caminho_pdf)

                input("\nPressione ENTER para fechar o navegador...")

            else:

                print("\nOPERAÇÃO CANCELADA.")

        except PlaywrightTimeoutError:

            print(
                "\nERRO: O botão ou link não apareceu dentro "
                "do tempo esperado."
            )

        except Exception as erro:

            print("\nERRO:", erro)

        finally:

            navegador.close()


if __name__ == "__main__":
    abrir_navegador()
