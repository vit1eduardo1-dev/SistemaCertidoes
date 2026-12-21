# Sistema de Certidões — cópia organizada

## Como executar no Windows

1. Extraia o ZIP em uma pasta nova. Não substitua diretamente o projeto antigo.
2. Abra a pasta SistemaCertidoes no VS Code.
3. Execute `instalar.bat` (ou, no PowerShell, `py -3.14 -m pip install -r requirements.txt`).
4. Execute `iniciar.bat` (ou `py -3.14 main_pyside.py`).
5. Use sua conta existente, se estiver entre os cadastros enviados, ou crie um cadastro.
   A versão não inclui sessão lembrada de outro computador.

Para emissão federal assistida, mantenha o Microsoft Edge instalado.

## Estrutura

- main_pyside.py: inicialização, cadastro e gerenciamento dos dados.
- interface_pyside.py: telas de login, perfis e menu principal.
- licensas.py: contas e perfis de usuários.
- notas_fiscais.py: central de importação de XMLs.
- automacao_receita.py: protótipo anterior de emissão/download via terminal, mantido para referência.
- AUTOMACAO_CNPJ/automacao_cnpjs.py: importação de Excel, PDF textual e Word e preparação de lote.
- AUTOMACAO_CNPJ/emissao_federal.py: novo teste de emissão individual assistida no Edge.
- dados.json e licencas.json: arquivos de dados enviados, preservados.
- documentos_pdf/: destino padrão dos PDFs.
- backups/: cópias de segurança.
- legado/empresas.py: arquivo inicial de Tkinter, sem funcionalidades completas.
- testes/teste_basico.py: testes locais de lógica.
- SistemaCertidoes.spec: configuração de build ajustada para main_pyside.py; o executável não foi gerado nem testado.

## Testar a emissão individual

1. Abra o sistema, entre na sua conta e clique em **Acessar sites oficiais**.
2. Clique em **Receita Federal — emissão individual (teste)**.
3. Escolha CNPJ ou CPF. Para CPF, preencha a data de nascimento completa.
4. Escolha a pasta e clique em **Emitir certidão**.
5. O Edge será aberto. Se houver CAPTCHA, cookies, erro de máscara ou intervenção do portal, conclua a etapa no navegador. O programa não tenta contornar as proteções do portal.
6. Se o link de download reconhecido estiver disponível, será baixado o PDF. O programa procura o documento informado e termos de certidão federal no texto antes de salvar. Essa conferência não equivale a verificar autenticidade/assinatura. Em caso de divergência, não salva como certidão.
7. O arquivo recebe o nome Certidao_Federal_<documento>.pdf. Se já existir, é adicionado um sufixo. Para cadastrar os PDFs na listagem, use Importar PDF ou Atualizar e ler PDFs (pasta padrão).

A tela é experimental: não foi testada no portal oficial nesta preparação. A resposta do site pode variar, inclusive em caso de indisponibilidade. Caso o portal não ofereça o link esperado, use o acesso manual. Nomes fantasia e emissão em lote continuam em preparação (não há emissão em lote real ainda).

## O que foi organizado

A versão principal, a interface e o controle de contas mais completos foram recuperados de arquivos anteriormente enviados. O conjunto mais recente anexado tinha uma versão parcial do arquivo principal, de 905 linhas, que terminava antes das telas e da inicialização. A versão mais completa inclui as funcionalidades que já haviam sido desenvolvidas. Foram removidos imports e funções duplicadas e um trecho inacessível, mantendo a organização dos módulos. O cadastro de cliente fecha após salvar com sucesso. A configuração PyInstaller aponta para o arquivo de entrada correto. O modo de salvar os dados após empacotamento foi preparado para a pasta do executável, mas não testado como EXE.

A imagem de diagnóstico (que contém dados pessoais) e versões antigas duplicadas não foram incluídas no ZIP. A sessão lembrada também não foi incluída por segurança. Os PDFs e backups reais do computador não foram disponibilizados; as pastas foram criadas vazias. Preserve os arquivos originais do computador.

## Verificações e limites

- Sintaxe dos arquivos Python conferida.
- Cinco testes locais de lógica: argumentos da interface, documentos e datas, salvamento sem sobrescrita, login/migração e leitura do Excel.
- Não foi possível executar a interface PySide6 neste ambiente nem validar o comportamento do site da Receita Federal. Teste no Windows antes de usar em produção.
- A importação em lote existente reconhece CNPJs numéricos; o teste individual também aceita o padrão alfanumérico com os dígitos finais numéricos.
- A importação de PDF não faz OCR de documentos digitalizados.
- As contas/perfis existem, mas o arquivo de dados atual é compartilhado localmente entre as contas. Antes de vender ou distribuir o programa para vários escritórios, implemente separação dos dados e permissões reais.
- O ZIP contém dados pessoais e hashes de contas dos JSONs fornecidos. Não o compartilhe publicamente.

Execute os testes locais (após instalar dependências): `py -3.14 testes/teste_basico.py`.
