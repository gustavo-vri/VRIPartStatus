# VRI PartStatus

Verifica o ciclo de vida dos partnumbers cadastrados no Texto Engenharia dos códigos
e gera um Excel com o status de cada PN:

- **Verde:** ativo
- **Laranja:** NRND (não recomendado para novos projetos), EOL/Last Time Buy, ou status indefinido
- **Vermelho:** obsoleto
- **Cinza:** PN não encontrado nas fontes. Conferir a digitação na aba "Revisar manualmente".

O mesmo Excel traz uma sugestão de alternativo para cada PN que não está ativo.

---

## 1. Instalação (uma vez)

1. Instale o **Python 3.11 ou superior** (python.org). Na instalação, marque **"Add python.exe to PATH"**.
2. Dê dois cliques em **`instalar.bat`**.
3. Abra o programa com **`executar.bat`**.

Para distribuir a outras pessoas sem instalar Python, rode `gerar_exe.bat`. Ele gera a pasta
`dist\VRI_PartStatus`.

**Logo:** salve o logo oficial da VRI como `assets\logo_vri.png` (PNG, de preferência com fundo
transparente). Enquanto ele não existir, aparece um logo provisório.

## 2. Chaves das bases de dados

Abra **Configurações → Fontes (APIs)**. Todas as fontes têm plano gratuito:

| Fonte | Onde obter | O que informar | Cota gratuita aprox. |
|---|---|---|---|
| Mouser | mouser.com → My Mouser → APIs → *Search API* | API Key | 1.000 consultas/dia |
| DigiKey | developer.digikey.com → Organization → *Production App* com **ProductInformation V4** | Client ID + Secret | 1.000 consultas/dia |
| Octopart (Nexar) | portal.nexar.com → Create app (Supply) | Client ID + Secret | conforme o plano |

As chaves ficam no **Gerenciador de Credenciais do Windows**, não em texto puro.

**Site do fabricante — Texas Instruments:** para os PNs da TI, o programa consulta a **API oficial
da TI**. O status informado pelo fabricante prevalece sobre o dos distribuidores, e o alternativo é
procurado entre as versões **ativas do mesmo CI** (mesmo número genérico, encapsulamento e pinos).
Exemplo: CD4028BM, obsoleto, tem como alternativo o CD4028BM96, ativo e no mesmo SOIC-16.

O acesso é gratuito, mas precisa de aprovação da TI:
1. Crie uma conta my.ti.com.
2. No portal de API da TI (ti.com/developer-api), crie um App com a **Product information API**.
3. Quando a TI aprovar, cole o Client ID e o Client Secret em Configurações e use **Testar conexão**.

Outros fabricantes não têm API pública. Para eles, vale o status que Mouser, DigiKey e Octopart
recebem dos avisos oficiais dos fabricantes (PCN/PDN).

**Reserva de cota:** 20% da cota diária de cada fonte fica guardada para a busca de alternativos.
Assim, os PNs obsoletos recebem sugestão no mesmo dia em que são encontrados.

## 3. Uso

1. Escolha a origem: **Planilha Excel** (por exemplo, a exportação "Consulta aos Textos dos
   Produtos" do Protheus) ou **TOTVS (API)**.
2. Ajuste os filtros. O padrão é o grupo de estoque **MPR**, só itens comprados. Deixe o grupo
   vazio para verificar todos.
3. Clique em **Iniciar verificação**.

Para testar sem chaves, marque **Modo demonstração**. Ele gera dados simulados, e o relatório
sai marcado como tal.

### Cotas e tempo

São cerca de 19 mil PNs únicos e a cota gratuita é de cerca de 1.000 consultas por dia por fonte.
Por isso, a **primeira verificação completa leva alguns dias**. Cada resposta fica guardada em
`dados\cache.sqlite` por 25 dias. Se a cota acabar, o relatório sai com os PNs restantes como
**PENDENTE**. Basta rodar de novo no dia seguinte: o programa retoma de onde parou.

## 4. Execução mensal automática

Rode **`agendar_mensal.bat`** uma vez. Ele cria uma tarefa no Agendador do Windows que roda todo
dia às 06:47 em modo automático:

- se a verificação do mês já foi concluída, o programa sai na hora;
- se ainda não foi, continua de onde parou (aproveitando as cotas diárias) até concluir.

Os relatórios ficam em `relatorios\`, e o histórico de execução fica em `logs\`.

Em **Configurações → Geral**, defina a origem do modo automático: `totvs`, ou `excel` com o
caminho da planilha.

## 5. Conexão com o TOTVS Protheus

Em **Configurações → TOTVS**, informe a URL REST (por exemplo, `https://servidor:8181/rest`),
o usuário e a senha. Depois use **Testar conexão**: o teste mostra os campos que o servidor devolve.

O padrão usa o endpoint genérico `/api/framework/v1/genericQuery` na tabela **SB1**, filtrando
os não bloqueados (`B1_MSBLQL <> '1'`). Os filtros ficam em `config.json` → `totvs.parametros`.

**Ponto de atenção para a TI:** o *Texto Engenharia* é um campo memo e normalmente não vem na
consulta genérica da SB1. A forma mais simples é a TI publicar um serviço REST (ADVPL/TLPP)
que devolva, por página:

```json
{ "items": [ { "B1_COD": "...", "B1_DESC": "...", "B1_TIPO": "MP", "B1_GRUPO": "MPR",
               "B1_MSBLQL": "2", "TEXTO_ENG": "texto completo..." } ],
  "hasNext": true }
```

Depois informe esse endpoint e o nome do campo de texto em Configurações. Enquanto isso não
existir, use a exportação em Excel.

## 6. Como o relatório é montado

**Extração dos PNs:** a primeira linha do Texto Engenharia é a descrição. As linhas seguintes
seguem o formato "PN FABRICANTE" ou "PN - FABRICANTE". Linhas de especificação (PCI, visores,
observações) são ignoradas. Itens não eletrônicos (PCI, stencil, parafusos etc.) ficam de fora.

**Status:** quando o fabricante informa o status (hoje, a TI), vale o dele. Nos demais casos, vale
o **mais crítico** entre os distribuidores. A coluna "Fontes divergem?" mostra quando as fontes
discordam.

**Regra dos alternativos:**

- **Passivos** (resistor, capacitor, indutor, rede resistiva, cristal):
  - mesmo valor;
  - tolerância igual ou melhor;
  - mesmo pitch e mesmo footprint.
  
  Por segurança, também são exigidos tensão ≥ (capacitor), potência ≥ (resistor) e dielétrico
  igual ou superior.
- **CIs, semicondutores e eletromecânicos:**
  - mesma função e mesmo footprint;
  - o pinout só é dado como confirmado quando a fonte declara o substituto como direto
    (pin-a-pin). Nos demais casos, o relatório pede conferência no datasheet;
  - se não houver alternativo com o mesmo footprint, sugere outro com a mesma função, marcado
    **"NECESSITA RE-PROJETO"**.
- Antes de buscar fora, o relatório mostra se o **mesmo código já tem outro PN ativo**, e também
  se o alternativo sugerido **já está cadastrado em outro código VRI**.
- Um "?" nos critérios significa que a fonte não informou aquele dado. Confira no datasheet antes
  de homologar.

**Abas do Excel:** Resumo · Partnumbers · Códigos (situação de cada código: OK / Atenção /
CRÍTICO, quando nenhum PN está ativo) · Revisar manualmente.

## 7. Instalador para qualquer computador (sem Python)

O repositório traz a automação `.github/workflows/build-windows.yml`. A cada envio (push) para a
branch `main`, o GitHub compila o programa num Windows e gera:

- `VRI_PartStatus_Setup_<versão>.exe`: instalador. Não pede administrador, cria atalhos e,
  opcionalmente, agenda a verificação mensal;
- `VRI_PartStatus_portatil_<versão>.zip`: versão portátil, basta extrair e rodar.

Para baixar, abra **Releases** no repositório: cada envio gera uma versão nova, e a mais recente
fica marcada como **Latest**.

Na versão instalada, as configurações e o cache ficam em `%LOCALAPPDATA%\VRI PartStatus`, e os
relatórios em `Documentos\VRI PartStatus\relatorios`.
