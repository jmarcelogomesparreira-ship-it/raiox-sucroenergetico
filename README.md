# 🏭 Raio-X Sucroenergético

**O ranking das usinas de açúcar e etanol do Brasil, montado só com dados oficiais.**

🔗 **Painel no ar:** https://jmarcelogomesparreira-ship-it.github.io/raiox-sucroenergetico/

Quem é quem no setor: onde fica cada usina, quanto etanol ela consegue produzir, quanto anidro vendeu, de onde sai a exportação de açúcar, quem publica balanço e quanto cada grupo pegou no BNDES.

![Início](prints/inicio.png)

## O que tem no painel

| Tela | O que mostra |
|---|---|
| **Início** | Números do setor, as 15 maiores, frases automáticas, usinas a até 120 km de Iturama/MG e capacidade por estado |
| **Ranking** | Todas as empresas, por grupo ou por CNPJ: usinas, estados, capacidade, anidro vendido, exportação estimada, receita e BNDES. Filtros e CSV |
| **Usinas** | Mapa com as 382 usinas (cana, milho e só açúcar), com a lista do que aparece na tela |
| **Empresa** | Ficha de cada grupo: unidades, capacidade desde 2018, exportação das cidades, balanço e operações do BNDES |
| **Finanças** | Receita, EBITDA calculado, lucro e dívida líquida ÷ EBITDA de quem publica na CVM |
| **Dinheiro** | BNDES para o setor por ano, maiores tomadores, todas as operações (com custo e prazo) e títulos no mercado (debêntures, CRA) |
| **Exportação** | Cidades com usina que mais exportam açúcar/etanol, quem exportou e quem não exportou, 2019 até hoje |
| **Reforma** | Linha do tempo da reforma tributária (2026–2033), o que muda para as usinas e um simulador: com a fatia do imposto da gasolina que o etanol vai pagar (40% a 90%, como manda a lei), o etanol continua abaixo dos 70% em cada estado? Mais quem depende mais do hidratado |
| **Evolução** | Capacidade cana × milho desde 2018, número de usinas, produção e matéria-prima por estado |

Também tem tour guiado, botão **?** em cada quadro, central de ajuda com glossário, modo TV e tema escuro.

![Ranking](prints/ranking.png)
![Mapa das usinas](prints/usinas.png)
![Ficha da empresa](prints/empresa.png)
![Exportação](prints/exportacao.png)
![Dinheiro](prints/dinheiro.png)
![Finanças](prints/financas.png)
![Evolução](prints/evolucao.png)
![Reforma](prints/reforma.png)

## Fontes

| Fonte | Dado |
|---|---|
| **ANP** — painel de produtores de etanol | Capacidade autorizada por usina (CNPJ, cidade), mês a mês desde 2018; produção e matéria-prima por estado |
| **ANP** — comercialização de etanol | Etanol anidro vendido às distribuidoras por fornecedor |
| **Comex Stat (MDIC)** | Exportação de açúcar (SH4 1701) e etanol (SH4 2207) por município |
| **CVM** — dados abertos | Balanços anuais (DFP) e ofertas públicas de títulos |
| **BNDES** — dados abertos | Operações de financiamento não automáticas, com CNPJ |
| **MAPA — SAPCANA** | Cadastro das usinas: tipo de produção (mista, etanol, açúcar) e as usinas que **só fazem açúcar**, que não estão na ANP. O site pede código de imagem, então o arquivo é baixado à mão e colocado em `dados/mapa/` (o coletor usa o mais recente) |
| **Receita Federal** (via BrasilAPI) | Capital social, abertura e sede da matriz |
| **ANP** — preços nos postos | Preço médio mensal do etanol hidratado e da gasolina comum por estado (simulador da reforma) |
| **ICMS do etanol por estado** | Tabela montada à mão (`dados/icms_etanol.json`) a partir de 7 tabelas públicas de 2026, com data e conferência por estado (confere / uma fonte / diverge). Não existe fonte oficial única: cada estado muda por decreto |
| **IBGE** (lista kelvins/municipios-brasileiros) | Coordenadas das cidades |

## Limites (importante)

- **Usinas só de açúcar** (12, como a Coruripe de Carneirinho/MG) vêm do MAPA e não têm capacidade de etanol.
- **Cana × milho:** a ANP não informa a matéria-prima de cada usina. As usinas de milho estão numa lista no `coletar.py`, conferida usina a usina em dez/2026. Usinas **flex** (cana e milho na mesma planta, como Usimat, Porto Seguro, Libra, São Martinho Quirinópolis, Usina Rio Verde e Pindorama) contam como cana e levam a marca "flex". Com isso, o milho é cerca de 14% da capacidade (era 0,6% em 2018).
- **ICMS muda por decreto.** Em Minas a alíquota do etanol já foi 16%, caiu para 9,29% em 2022 e hoje aparece como 13,08%. O simulador usa a tabela levantada à mão e avisa isso na tela; BA, AL e MT têm fontes divergentes.
- **Capacidade não é produção.** A produção por usina não é pública; a ANP divulga só por estado. E a capacidade é só de etanol, sem o açúcar.
- **Exportação por empresa é estimativa.** O Comex Stat não divulga exportação por empresa (sigilo fiscal), só por cidade da empresa exportadora. Quando a usina vende para uma trading, o valor cai na cidade da trading.
- **Faturamento só de quem é companhia aberta na CVM.** A maioria das usinas é fechada.
- **BNDES:** só operações não automáticas, em valores da época.
- **Grupos:** a junção de CNPJs em grupos é feita pelo nome, com uma lista aberta no `coletar.py`.

## Como funciona

```
coletar.py  →  dados/dados.js (+ dados.json, ranking_empresas.csv, usinas.csv)  →  index.html
```

- `coletar.py` (Python + pandas) baixa e cruza as fontes. Se uma fonte falhar, mantém a versão anterior dela.
- O robô `.github/workflows/atualizar.yml` roda todo dia 12 (a ANP atualiza a capacidade uma vez por mês) e também pode ser disparado à mão em **Actions → Atualizar dados → Run workflow**.
- `index.html` é um arquivo único, com Chart.js e Leaflet em `vendor/`.

---

Feito por **Marcelo José Gomes Parreira**, de Iturama/MG · [LinkedIn](https://www.linkedin.com/in/marcelo-jos%C3%A9-gomes-parreira-101b352ab)
