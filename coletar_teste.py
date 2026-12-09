"""Robô de TESTE das fontes do Raio-X Sucroenergético.

Baixa amostras de cada fonte e grava em dados/amostras/ para conferência.
Cada fonte roda separada: se uma falhar, as outras continuam.
"""
import csv, io, json, re, time, zipfile, traceback
from pathlib import Path
from urllib.parse import urljoin

import requests
import pandas as pd

OUT = Path("dados/amostras"); OUT.mkdir(parents=True, exist_ok=True)
BRUTO = Path("dados/brutos"); BRUTO.mkdir(parents=True, exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (raiox-sucroenergetico; projeto de portfolio)"
REL = []          # linhas do relatório
PALAVRAS = r"A[ÇC][UÚ]CAR|[AÁ]LCOOL|ETANOL|USINA|BIOENERGI|SUCRO|CANA|AGROINDUSTRIAL|DESTILARIA|ENERGETICA"


def log(txt):
    print(txt, flush=True)
    REL.append(txt)


def get(url, **kw):
    for i in range(3):
        try:
            r = S.get(url, timeout=kw.pop("timeout", 120), **kw)
            return r
        except Exception as e:
            log(f"   tentativa {i+1} falhou em {url}: {e}")
            time.sleep(5)
    return None


def ler_csv_bytes(b):
    """Lê CSV tentando encodings e separadores."""
    for enc in ("utf-8-sig", "latin-1"):
        try:
            txt = b.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    amostra = txt[:5000]
    sep = ";" if amostra.count(";") > amostra.count(",") else ","
    return pd.read_csv(io.StringIO(txt), sep=sep, dtype=str, low_memory=False), enc, sep


def resumo_df(nome, df, extra=""):
    log(f"   -> {nome}: {len(df):,} linhas, {len(df.columns)} colunas {extra}")
    log(f"      colunas: {list(df.columns)}")
    df.head(30).to_csv(OUT / f"{nome}_amostra.csv", index=False)


def secao(t):
    log("\n## " + t)


# ---------------------------------------------------------------- ANP
def anp():
    secao("ANP — usinas de etanol (capacidade, produção, matéria-prima, tancagem)")
    paginas = [
        "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/painel-de-produtores-de-derivados-producao-de-biocombustiveis",
        "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/producao-de-biocombustiveis",
        "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos",
        "https://www.gov.br/anp/pt-br/assuntos/producao-e-fornecimento-de-biocombustiveis/etanol",
        "https://www.gov.br/anp/pt-br/assuntos/producao-e-fornecimento-de-biocombustiveis/autorizacao-para-producao-de-biocombustiveis",
    ]
    links = set()
    for p in paginas:
        r = get(p)
        if not r or r.status_code != 200:
            log(f"   página {p} -> {r.status_code if r else 'erro'}")
            continue
        hrefs = re.findall(r'href="([^"]+)"', r.text)
        for h in hrefs:
            u = urljoin(p, h)
            if re.search(r"\.(csv|zip|xlsx?|ods)(/|$|@@|\?)", u, re.I) and re.search(r"etanol|usina|planta|autoriz|produtor", u, re.I):
                links.add(u.split("/@@")[0] if "/@@" in u else u)
        # sub-páginas com 'painel' ou 'etanol' (1 nível)
        for h in hrefs:
            u = urljoin(p, h)
            if "gov.br/anp" in u and re.search(r"painel-de-produtores|etanol", u) and not re.search(r"\.(pdf|csv|zip|xlsx?)", u):
                if u not in paginas and len(paginas) < 25:
                    paginas.append(u)
    base = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/arquivos-painel-de-produtores-de-derivados-producao-de-biocombustiveis/"
    for n in ("etanol-capacidade", "etanol-producao", "etanol-materia-prima", "etanol-tancagem"):
        links.add(base + n + ".csv")
    log(f"   páginas olhadas: {len(paginas)}; links candidatos: {len(links)}")
    for u in sorted(links):
        log(f"   link: {u}")
    (OUT / "anp_links.txt").write_text("\n".join(sorted(links)), encoding="utf-8")

    for u in sorted(links):
        r = get(u, timeout=300)
        if not r or r.status_code != 200 or len(r.content) < 200:
            log(f"   X {u} -> {r.status_code if r else 'erro'}")
            continue
        nome = re.sub(r"[^a-z0-9]+", "_", u.rsplit("/", 1)[-1].lower()).strip("_")[:60]
        ct = r.headers.get("content-type", "")
        log(f"   OK {u} ({len(r.content)/1e6:.1f} MB, {ct})")
        if len(r.content) < 40e6:
            (BRUTO / ("anp_" + nome)).write_bytes(r.content)
        try:
            if u.lower().endswith(".csv") and "html" not in ct:
                df, enc, sep = ler_csv_bytes(r.content)
                resumo_df("anp_" + nome, df, f"(enc {enc}, sep '{sep}')")
                for c in df.columns:
                    if re.search(r"m[eê]s|ano|data", c, re.I):
                        vals = df[c].dropna().unique()
                        log(f"      {c}: {len(vals)} valores, ex.: {list(vals[:3])} ... {list(vals[-3:])}")
                    if re.search(r"cnpj", c, re.I):
                        log(f"      {c}: {df[c].nunique()} CNPJs distintos")
            elif re.search(r"\.xlsx?$", u, re.I):
                xl = pd.read_excel(io.BytesIO(r.content), sheet_name=None, dtype=str)
                for aba, df in xl.items():
                    resumo_df(f"anp_{nome}_{aba}"[:70], df)
        except Exception as e:
            log(f"   erro lendo {u}: {e}")


# ---------------------------------------------------------------- CVM
def cvm():
    secao("CVM — companhias abertas do setor, balanços (DFP) e ofertas (debêntures/CRA)")
    r = get("https://dados.cvm.gov.br/dados/CIA_ABERTA/CAD/DADOS/cad_cia_aberta.csv")
    if not r or r.status_code != 200:
        log(f"   cadastro -> {r.status_code if r else 'erro'}"); return
    cad, _, _ = ler_csv_bytes(r.content)
    resumo_df("cvm_cadastro", cad)
    log(f"   setores com açúcar/álcool: {[s for s in cad['SETOR_ATIV'].dropna().unique() if re.search('çúcar|lcool|Agricult', s)]}")
    m = cad["SETOR_ATIV"].fillna("").str.contains("çúcar|lcool", regex=True) | cad["DENOM_SOCIAL"].fillna("").str.upper().str.contains(PALAVRAS, regex=True)
    setor = cad[m]
    setor.to_csv(OUT / "cvm_cadastro_setor.csv", index=False)
    log(f"   empresas do setor no cadastro: {len(setor)} (ativas: {(setor['SIT']=='ATIVO').sum()})")
    for _, x in setor[setor["SIT"] == "ATIVO"].iterrows():
        log(f"      {x['CNPJ_CIA']} | {x['DENOM_SOCIAL']} | {x.get('CATEG_REG','')} | {x.get('SETOR_ATIV','')}")
    cnpjs = set(setor["CNPJ_CIA"])

    for ano in (2024, 2025):
        u = f"https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{ano}.zip"
        r = get(u, timeout=600)
        if not r or r.status_code != 200:
            log(f"   DFP {ano} -> {r.status_code if r else 'erro'}"); continue
        z = zipfile.ZipFile(io.BytesIO(r.content))
        log(f"   DFP {ano}: {len(z.namelist())} arquivos; ex.: {z.namelist()[:6]}")
        for arq in z.namelist():
            if re.search(r"_(DRE|BPP|BPA|DFC_MI)_con_", arq):
                df, _, _ = ler_csv_bytes(z.read(arq))
                f = df[df["CNPJ_CIA"].isin(cnpjs) & (df["ORDEM_EXERC"] == "ÚLTIMO")]
                f.to_csv(OUT / f"cvm_{arq.replace('.csv','')}_setor.csv", index=False)
                log(f"      {arq}: {len(f)} linhas do setor; colunas {list(df.columns)}")
                if "_DRE_" in arq:
                    rec = f[f["CD_CONTA"] == "3.01"][["DENOM_CIA", "DT_FIM_EXERC", "VL_CONTA", "ESCALA_MOEDA"]]
                    log("      Receita líquida (3.01):\n" + rec.to_string(index=False))

    for u in ("https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip",
              "https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.csv"):
        r = get(u, timeout=300)
        if not r or r.status_code != 200:
            log(f"   {u} -> {r.status_code if r else 'erro'}"); continue
        arquivos = {}
        if u.endswith(".zip"):
            z = zipfile.ZipFile(io.BytesIO(r.content))
            arquivos = {n: z.read(n) for n in z.namelist() if n.endswith(".csv")}
        else:
            arquivos = {"oferta_distribuicao.csv": r.content}
        for n, b in arquivos.items():
            df, _, _ = ler_csv_bytes(b)
            texto = df.astype(str).agg(" ".join, axis=1).str.upper()
            f = df[texto.str.contains(PALAVRAS, regex=True)]
            resumo_df("cvm_" + n.replace(".csv", ""), df, f"| linhas do setor: {len(f)}")
            f.to_csv(OUT / f"cvm_{n.replace('.csv','')}_setor.csv", index=False)
        break


# ---------------------------------------------------------------- BNDES
def bndes():
    secao("BNDES — operações de financiamento com CNPJ")
    r = get("https://dadosabertos.bndes.gov.br/api/3/action/package_search?q=operacoes%20financiamento&rows=20")
    if not r or r.status_code != 200:
        log(f"   CKAN -> {r.status_code if r else 'erro'}"); return
    recursos = []
    for p in r.json()["result"]["results"]:
        for res in p.get("resources", []):
            recursos.append((p["name"], res.get("name"), res.get("format"), res.get("url")))
    for x in recursos:
        log(f"   recurso: {x}")
    alvo = [x for x in recursos if x[2] and x[2].upper() == "CSV" and re.search(r"n[aã]o.autom", (x[1] or "") + (x[3] or ""), re.I)]
    for _, nome, _, url in alvo[:2]:
        log(f"   baixando {nome}: {url}")
        r = get(url, timeout=900)
        if not r or r.status_code != 200:
            log(f"   -> {r.status_code if r else 'erro'}"); continue
        df, enc, sep = ler_csv_bytes(r.content)
        resumo_df("bndes_" + re.sub(r"\W+", "_", nome.lower())[:40], df, f"(enc {enc}, {len(r.content)/1e6:.0f} MB)")
        texto = df.astype(str).agg(" ".join, axis=1).str.upper()
        f = df[texto.str.contains(PALAVRAS, regex=True)]
        f.to_csv(OUT / "bndes_setor.csv", index=False)
        log(f"   linhas com palavras do setor: {len(f)}")
        cl = [c for c in df.columns if re.search("cliente", c, re.I)]
        if cl:
            log("   top clientes do setor por nº de linhas:\n" + f[cl[0]].value_counts().head(25).to_string())


# ---------------------------------------------------------------- COMEX
def comex():
    secao("Comex Stat — exportação de açúcar (1701) e etanol (2207) por município")
    corpo = {"flow": "export", "monthDetail": False,
             "period": {"from": "2025-01", "to": "2025-12"},
             "filters": [{"filter": "heading", "values": ["1701", "2207"]}],
             "details": ["city", "heading"], "metrics": ["metricFOB", "metricKG"]}
    for url in ("https://api-comexstat.mdic.gov.br/cities?language=pt",):
        try:
            r = S.post(url, json=corpo, timeout=180, verify=False)
            log(f"   POST {url} -> {r.status_code}")
            j = r.json()
            lista = j.get("data", {}).get("list", [])
            log(f"   linhas: {len(lista)}; exemplo: {lista[:3]}")
            if lista:
                df = pd.DataFrame(lista)
                df.to_csv(OUT / "comex_municipios_2025.csv", index=False)
                df["fob"] = pd.to_numeric(df.get("metricFOB"), errors="coerce")
                log("   top 20 municípios (FOB):\n" + df.sort_values("fob", ascending=False).head(20).to_string(index=False))
            else:
                log(f"   resposta: {str(j)[:800]}")
        except Exception as e:
            log(f"   erro API cities: {e}")
    # base bruta (fallback)
    for u in ("https://balanca.economia.gov.br/balanca/bd/comexstat-bd/mun/EXP_2025_MUN.csv",):
        r = get(u, timeout=600, verify=False)
        if not r or r.status_code != 200:
            log(f"   {u} -> {r.status_code if r else 'erro'}"); continue
        df, enc, sep = ler_csv_bytes(r.content)
        log(f"   base bruta: {len(df):,} linhas, colunas {list(df.columns)}")
        f = df[df["SH4"].astype(str).isin(["1701", "2207"])]
        f.to_csv(OUT / "comex_bruto_mun_2025_acucar_etanol.csv", index=False)
        log(f"   linhas 1701/2207: {len(f)}; municípios: {f['CO_MUN'].nunique()}")


# ---------------------------------------------------------------- CNPJ
def cnpj():
    secao("CNPJ — dados cadastrais (BrasilAPI / minhareceita)")
    cnpjs = []
    for p in BRUTO.glob("anp_etanol_capacidade*"):
        try:
            df, _, _ = ler_csv_bytes(p.read_bytes())
            c = [x for x in df.columns if "CNPJ" in x.upper()][0]
            cnpjs = list(df[c].dropna().astype(str).str.replace(r"\D", "", regex=True).str.zfill(14).unique())
        except Exception as e:
            log(f"   erro pegando CNPJs: {e}")
    if not cnpjs:
        cnpjs = ["12229415000110", "51466860000156"]  # exemplos
    log(f"   CNPJs na lista: {len(cnpjs)}; testando 8")
    res = []
    for c in cnpjs[:8]:
        for base in ("https://brasilapi.com.br/api/cnpj/v1/", "https://minhareceita.org/"):
            r = get(base + c, timeout=60)
            ok = r is not None and r.status_code == 200
            log(f"   {base}{c} -> {r.status_code if r else 'erro'}")
            if ok:
                j = r.json()
                res.append({k: j.get(k) for k in ("cnpj", "razao_social", "nome_fantasia", "municipio", "uf", "cnae_fiscal", "cnae_fiscal_descricao", "porte", "capital_social", "data_inicio_atividade", "codigo_municipio_ibge", "descricao_identificador_matriz_filial")})
                break
            time.sleep(1)
    (OUT / "cnpj_amostra.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"   respostas OK: {len(res)}")


if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()
    for f in (anp, cvm, bndes, comex, cnpj):
        try:
            f()
        except Exception:
            log(f"   ERRO GERAL em {f.__name__}:\n{traceback.format_exc()}")
    (OUT / "RELATORIO.md").write_text("# Relatório do robô de teste\n" + "\n".join(REL), encoding="utf-8")
    print("FIM")
