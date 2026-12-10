"""Raio-X Sucroenergético — coletor de dados.

Fontes (todas públicas):
  ANP ........ capacidade de produção de etanol por usina (CNPJ, cidade) desde 2018,
               produção e matéria-prima por estado, etanol anidro vendido por empresa
  Comex Stat . exportação de açúcar (SH4 1701) e etanol (2207) por município
  CVM ........ balanços (DFP) das companhias abertas do setor e ofertas de títulos
  BNDES ...... operações de financiamento não automáticas (com CNPJ)
  BrasilAPI .. cadastro do CNPJ da matriz de cada empresa
  IBGE ....... coordenadas dos municípios (lista kelvins/municipios-brasileiros)

Gera dados/dados.js, dados/dados.json e CSVs. Se uma fonte falhar, usa a versão
anterior dela que estiver em dados/dados.json.
"""
import io, json, os, re, time, unicodedata, zipfile, datetime as dt
from pathlib import Path
from urllib.parse import urljoin

import requests
import pandas as pd

D = Path("dados"); D.mkdir(exist_ok=True)
CACHE = D / "cache"; CACHE.mkdir(exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (raiox-sucroenergetico; projeto de portfolio)"
LOCAL = os.environ.get("LOCAL") == "1"   # usa só o que estiver em dados/cache
AVISOS = []


def aviso(t):
    print("AVISO:", t, flush=True); AVISOS.append(t)


def baixar(nome, url, timeout=300, **kw):
    """Baixa com cache. Em modo LOCAL só lê o cache."""
    p = CACHE / nome
    if LOCAL or (p.exists() and time.time() - p.stat().st_mtime < 3600):
        if p.exists():
            return p.read_bytes()
        raise RuntimeError(f"sem cache local para {nome}")
    for i in range(3):
        try:
            r = S.get(url, timeout=timeout, **kw)
            if r.status_code == 200 and len(r.content) > 100:
                p.write_bytes(r.content)
                return r.content
            print(f"  {url} -> {r.status_code}")
        except Exception as e:
            print(f"  tentativa {i+1}: {e}")
        time.sleep(5)
    raise RuntimeError(f"falhou: {url}")


def csv_bytes(b, sep=None):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            t = b.decode(enc); break
        except UnicodeDecodeError:
            pass
    if sep is None:
        cab = t.split("\n", 1)[0]
        sep = ";" if cab.count(";") > cab.count(",") else ","
    return pd.read_csv(io.StringIO(t), sep=sep, dtype=str, low_memory=False)


def num(s):
    """'1.234,5' ou '1234.5' -> float"""
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return None
    s = str(s).strip()
    if not s or s.lower() == "nan":
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z0-9 ]+", " ", s).split())


def raiz(c):
    return re.sub(r"\D", "", str(c)).zfill(14)[:8]


def dv_cnpj(base12):
    def d(b, pesos):
        s = sum(int(x) * p for x, p in zip(b, pesos)); r = s % 11
        return "0" if r < 2 else str(11 - r)
    d1 = d(base12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    d2 = d(base12 + d1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return base12 + d1 + d2


UFS = {"Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM", "Bahia": "BA", "Ceará": "CE",
       "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO", "Maranhão": "MA", "Mato Grosso": "MT",
       "Mato Grosso do Sul": "MS", "Minas Gerais": "MG", "Pará": "PA", "Paraíba": "PB", "Paraná": "PR",
       "Pernambuco": "PE", "Piauí": "PI", "Rio de Janeiro": "RJ", "Rio Grande do Norte": "RN",
       "Rio Grande do Sul": "RS", "Rondônia": "RO", "Roraima": "RR", "Santa Catarina": "SC",
       "São Paulo": "SP", "Sergipe": "SE", "Tocantins": "TO"}
UF_COD = {"11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP", "17": "TO", "21": "MA",
          "22": "PI", "23": "CE", "24": "RN", "25": "PB", "26": "PE", "27": "AL", "28": "SE", "29": "BA",
          "31": "MG", "32": "ES", "33": "RJ", "35": "SP", "41": "PR", "42": "SC", "43": "RS", "50": "MS",
          "51": "MT", "52": "GO", "53": "DF"}

# Usinas de etanol de milho/cereais (por nome). Lista conferida à mão; as demais são tratadas como cana.
# Atenção: "ALVORADA BIOENERGIA S/A" (CNPJ 21.706.155, MG) é usina antiga de CANA; a de milho é a AGRICOLA ALVORADA (MT).
# Conferido uma a uma em dez/2026 (NovaCana, BNDES, notícias): Evermat, RRP Energia, Agrícola Alvorada,
# Jataí Agroindústria (VMG), GEM e Cereale são 100% milho/cereais; Caramuru Sorriso faz etanol de soja.
MILHO = r"EVERMAT|RRP ENERGIA|AGRICOLA ALVORADA|JATAI AGROINDUSTRIA|GEM AGROINDUSTRIAL|CEREALE|TRES TENTOS|CARAMURU|NUTRIBIO|INPASA|FS I |FS INDUSTRIA|FS IND|NEOMILLE|SAFRAS IND|ALCOOLQUIMICA CANTAGALO|ETAMIL|GREENPLAINS|SAN MARTIN ETANOL|BIOMIL|CERRADO ENERGIA|ALVEAN ETANOL|PRIMAVERA BIOENERGIA|MAIZ|MILHO|AMAGGI|BE8|FIAGRIL|ALTO ALEGRE ETANOL DE MILHO|PRIMAVERA DO LESTE|LDC BIOENERGIA? DE MILHO"

# Usinas flex (cana + milho/cereais na mesma unidade), conferidas em dez/2026. Contam como cana na capacidade,
# mas ganham a marca "flex". Formato: (padrão no nome, município ou None)
FLEX = [(r"USIMAT", None), (r"PORTO SEGURO NEGOCIOS", None), (r"DESTILARIA DE ALCOOL LIBRA", None),
        (r"SAO MARTINHO", "QUIRINOPOLIS"), (r"PINDORAMA", None), (r"USINA RIO VERDE", None)]


def eh_flex(razao, municipio):
    n, m = norm(razao), norm(municipio)
    return any(re.search(p, n) and (mu is None or mu == m) for p, mu in FLEX)


# Grupos com várias razões sociais/CNPJ raiz (só os casos inequívocos pelo nome)
GRUPOS = [(r"^RAIZEN", "Raízen"), (r"^ATVOS", "Atvos"), (r"^TEREOS", "Tereos"), (r"^BP BIOENERGIA|^BP BUNGE|^BUNGE BIOENERGIA", "BP Bunge Bioenergia"),
          (r"^ADECOAGRO", "Adecoagro"), (r"^INPASA", "Inpasa"), (r"^FS ", "FS"), (r"^SAO MARTINHO", "São Martinho"),
          (r"^JALLES MACHADO|^UNIDADE OTAVIO LAGE", "Jalles"), (r"^CERRADINHO|^NEOMILLE", "Cerradinho"),
          (r"^S A USINA CORURIPE|^USINA CORURIPE", "Coruripe"), (r"^CMAA", "CMAA"), (r"^COCAL ", "Cocal"),
          (r"^COLOMBO AGROINDUSTRIA", "Colombo"), (r"^USINA ALTA MOGIANA", "Alta Mogiana"), (r"^ZILOR|^AGRICOLA BARRA GRANDE|^ACUCAREIRA QUATA", "Zilor"),
          (r"^USINA DELTA", "Delta"), (r"^PEDRA AGROINDUSTRIAL", "Pedra Agroindustrial"), (r"^SJC BIOENERGIA", "SJC Bioenergia"),
          (r"^USINA SANTA ADELIA", "Santa Adélia"), (r"^CLEALCO", "Clealco"), (r"^COFCO", "Cofco")]


def grupo_de(razao):
    n = norm(razao)
    for pad, g in GRUPOS:
        if re.search(pad, n):
            return g
    n = re.sub(r"\b(EM RECUPERACAO JUDICIAL|RECUPERACAO JUDICIAL|S A|SA|S/A|LTDA|EIRELI|ME|EPP)\b", " ", n)
    return " ".join(n.split()).title()[:60]


def anterior():
    p = D / "dados.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


# ------------------------------------------------------------------ ANP
ANP_PAGINAS = [
    "https://www.gov.br/anp/pt-br/assuntos/producao-e-fornecimento-de-biocombustiveis/etanol",
    "https://www.gov.br/anp/pt-br/assuntos/distribuicao-e-revenda/comercializacao-de-etanol",
    "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos",
]
ANP_PB = "https://www.gov.br/anp/pt-br/assuntos/producao-e-fornecimento-de-biocombustiveis/etanol/arquivos-etanol/pb-da-etanol.zip"
ANP_FORN = "https://www.gov.br/anp/pt-br/assuntos/distribuicao-e-revenda/arquivos-comercializacao-de-etanol/safra-2026-2027/meta-contratacao-e-estoque-de-etanol-anidro-fornecedores.xlsx"


def achar_link(padrao, padrao_fallback):
    if LOCAL:
        return padrao_fallback
    achados = []
    for p in ANP_PAGINAS:
        try:
            r = S.get(p, timeout=60)
            for h in re.findall(r'href="([^"]+)"', r.text):
                u = urljoin(p, h).split("/@@")[0]
                if re.search(padrao, u):
                    achados.append(u)
        except Exception as e:
            print("  página", p, e)
    if achados:
        achados.sort(reverse=True)   # safra mais recente primeiro (o ano está no caminho)
        return achados[0]
    return padrao_fallback


def anp():
    z = zipfile.ZipFile(io.BytesIO(baixar("anp_pb_da_etanol.zip", achar_link(r"pb-da-etanol\.zip$", ANP_PB))))
    caps = []
    for n in z.namelist():
        if "Capacidade" in n:
            df = csv_bytes(z.read(n), sep=",")
            df.columns = ["mes", "razao", "cnpj", "regiao", "estado", "municipio", "anidro", "hidratado"]
            caps.append(df)
        elif "Mat" in n:
            mp = csv_bytes(z.read(n), sep=","); mp.columns = ["mes", "regiao", "estado", "produto", "t"]
        elif "Produ" in n:
            pr = csv_bytes(z.read(n), sep=","); pr.columns = ["mes", "regiao", "estado", "hidratado", "anidro"]
    cap = pd.concat(caps, ignore_index=True)
    cap["cnpj"] = cap["cnpj"].str.replace(r"\D", "", regex=True).str.zfill(14)
    for c in ("anidro", "hidratado"):
        cap[c] = cap[c].map(num).fillna(0)
    cap["total"] = cap["anidro"] + cap["hidratado"]
    cap["ym"] = cap["mes"].str[3:] + "-" + cap["mes"].str[:2]
    cap["uf"] = cap["estado"].map(UFS)
    for d in (mp, pr):
        d["ym"] = d["mes"].str[3:] + "-" + d["mes"].str[:2]
        d["uf"] = d["estado"].map(UFS)
    mp["t"] = mp["t"].map(num)
    for c in ("hidratado", "anidro"):
        pr[c] = pr[c].map(num).fillna(0)

    # fornecedores de anidro (volume vendido no ano anterior, por CNPJ)
    forn = None
    try:
        xb = baixar("anp_fornecedores.xlsx", achar_link(r"meta-contratacao-e-estoque-de-etanol-anidro-fornecedores\.xlsx$", ANP_FORN))
        xl = pd.read_excel(io.BytesIO(xb), sheet_name=None, header=None, dtype=str)
        abas = [a for a in xl if a.lower().startswith("fornecedores")]
        df = xl[abas[-1]]
        lin = [i for i, r in df.iterrows() if any(str(v).strip() == "CNPJ" for v in r.tolist())][0]
        cab = [str(v) for v in df.loc[lin].tolist()]
        corpo = df.loc[lin + 1:].copy(); corpo.columns = cab
        ccomerc = [c for c in cab if "comercializado" in c.lower()][0]
        ano_ref = re.search(r"(20\d\d)", ccomerc).group(1)
        corpo = corpo[corpo["CNPJ"].map(lambda v: len(re.sub(r"\D", "", str(v))) >= 6 and not str(v).strip().startswith("("))]
        forn = pd.DataFrame({
            "raiz": corpo["CNPJ"].astype(str).str.replace(r"\.0$", "", regex=True).map(raiz),
            "razao": corpo["Razão Social"].astype(str).str.strip(),
            "qualif": corpo["Qualificação"].astype(str).str.strip(),
            "anidro_vendido": corpo[ccomerc].map(num)})
        forn.attrs["ano"] = ano_ref
        print(f"  fornecedores de anidro: {len(forn)} (ano {ano_ref}), aba {abas[-1]}")
    except Exception as e:
        aviso(f"ANP fornecedores de anidro: {e}")
    return cap, mp, pr, forn


# ------------------------------------------------------------------ MAPA (SAPCANA)
def mapa():
    """Cadastro de usinas do MAPA (SAPCANA). O site pede código de imagem, então o arquivo
    é baixado à mão e colocado em dados/mapa/ (usa o mais recente pelo nome)."""
    arqs = sorted((D / "mapa").glob("*.xls*"))
    if not arqs:
        aviso("MAPA: nenhum arquivo em dados/mapa/ (usinas só de açúcar ficam de fora)")
        return None
    df = pd.read_excel(arqs[-1], header=0, dtype=str)
    df = df.iloc[:, :11]
    df.columns = ["tot", "totuf", "uf", "cod", "fantasia", "razao", "cidade", "cnpj", "cep", "data", "producao"]
    df = df[df["uf"].fillna("").str.len() == 2].copy()
    df["cnpj"] = df["cnpj"].str.replace(r"\D", "", regex=True).str.zfill(14)
    df.attrs["arquivo"] = arqs[-1].name
    m = re.search(r"(\d{2})(\d{2})(\d{4})", arqs[-1].name)
    df.attrs["data"] = f"{m.group(1)}/{m.group(2)}/{m.group(3)}" if m else ""
    print(f"  MAPA: {len(df)} unidades ({arqs[-1].name})")
    return df


# ------------------------------------------------------------------ PREÇOS NOS POSTOS (ANP)
ANP_PRECOS = ("https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/precos/"
              "precos-revenda-e-de-distribuicao-combustiveis/shlp/mensal/")
UF_NOME = {norm(k): v for k, v in UFS.items()}


def precos():
    """Preço médio de revenda do etanol hidratado e da gasolina comum por estado (R$/l), últimos 36 meses.
    Se a planilha da ANP falhar, usa a do painel Câmbio Doce (mesma fonte, já tratada)."""
    out = {}
    try:
        for arq, uf_fixa in (("mensal-estados-desde-jan2013.xlsx", None), ("mensal-brasil-desde-jan2013.xlsx", "BR")):
            b = pd.read_excel(io.BytesIO(baixar("anp_" + arq, ANP_PRECOS + arq, timeout=300)), header=None)
            lin = next(i for i in range(40) if (b.iloc[i].fillna("").astype(str).str.strip().str.upper() == "PRODUTO").any())
            d = b.iloc[lin + 1:].copy(); d.columns = [str(c).strip() for c in b.iloc[lin]]
            d = d[d["PRODUTO"].astype(str).str.upper().isin(["ETANOL HIDRATADO", "GASOLINA COMUM"])]
            d["mes"] = pd.to_datetime(d["MÊS"]).dt.strftime("%Y-%m")
            d["preco"] = pd.to_numeric(d["PREÇO MÉDIO REVENDA"], errors="coerce")
            d["uf"] = uf_fixa or d["ESTADO"].map(lambda x: UF_NOME.get(norm(x)))
            for (uf, mes), g in d.dropna(subset=["uf", "preco"]).groupby(["uf", "mes"]):
                v = dict(zip(g["PRODUTO"].str.upper(), g["preco"]))
                out.setdefault(uf, {})[mes] = [round(v.get("ETANOL HIDRATADO", float("nan")), 3), round(v.get("GASOLINA COMUM", float("nan")), 3)]
        fonte = "ANP"
    except Exception as e:
        print("  preços ANP:", e, "→ usando o Câmbio Doce")
        j = json.loads(baixar("cambio_doce.json", "https://raw.githubusercontent.com/jmarcelogomesparreira-ship-it/dolar-acucar-etanol/main/dados/dados.json"))
        out = j["anp"]["mensal"]; fonte = "ANP (via Câmbio Doce)"
    meses = sorted({m for v in out.values() for m in v})[-36:]
    out = {uf: {m: v[m] for m in meses if m in v} for uf, v in out.items()}
    print(f"  preços: {len(out)} UFs, até {meses[-1]} ({fonte})")
    return {"fonte": fonte, "meses": meses, "uf": out}


# ------------------------------------------------------------------ MUNICÍPIOS
def municipios():
    b = baixar("municipios.csv", "https://raw.githubusercontent.com/kelvins/municipios-brasileiros/main/csv/municipios.csv")
    m = csv_bytes(b, sep=",")
    m["uf"] = m["codigo_uf"].map(UF_COD)
    m["chave"] = m["nome"].map(norm) + "|" + m["uf"]
    # grafias diferentes entre ANP e IBGE
    extra = m[m["chave"].isin(["ARES|RN"])].copy(); extra["chave"] = extra["chave"].str.replace("ARES|RN", "AREZ|RN", regex=False)
    m = pd.concat([m, extra], ignore_index=True)
    m["latitude"] = m["latitude"].astype(float); m["longitude"] = m["longitude"].astype(float)
    return m


# ------------------------------------------------------------------ COMEX
def comex(anos):
    linhas = []
    for ano in anos:
        nome = f"comex_{ano}.json"
        try:
            p = CACHE / nome
            if LOCAL:
                j = json.loads(p.read_text(encoding="utf-8"))
            else:
                fim = f"{ano}-12"
                corpo = {"flow": "export", "monthDetail": False, "period": {"from": f"{ano}-01", "to": fim},
                         "filters": [{"filter": "heading", "values": ["1701", "2207"]}],
                         "details": ["city", "heading"], "metrics": ["metricFOB", "metricKG"]}
                j = None
                for i in range(3):
                    try:
                        r = S.post("https://api-comexstat.mdic.gov.br/cities?language=pt", json=corpo, timeout=180, verify=False)
                        if r.status_code == 200:
                            j = r.json(); break
                    except Exception as e:
                        print("  comex", ano, e)
                    time.sleep(5)
                if j is None:
                    raise RuntimeError("sem resposta")
                p.write_text(json.dumps(j), encoding="utf-8")
            for x in j["data"]["list"]:
                nm, uf = x["noMunMinsgUf"].rsplit(" - ", 1)
                linhas.append({"ano": int(x["year"]), "chave": norm(nm) + "|" + uf, "mun": nm, "uf": uf,
                               "sh4": x["headingCode"], "fob": float(x["metricFOB"]), "kg": float(x["metricKG"])})
        except Exception as e:
            aviso(f"Comex {ano}: {e}")
    return pd.DataFrame(linhas)


def comex_meses():
    """Até que mês vai o ano corrente no Comex."""
    try:
        if LOCAL:
            return None
        r = S.get("https://api-comexstat.mdic.gov.br/general/dates/updated", timeout=60, verify=False)
        j = r.json()["data"]
        return f"{j['year']}-{int(j['monthNumber']):02d}"
    except Exception:
        return None


# ------------------------------------------------------------------ CVM
CONTAS = {"DRE": {"3.01": "receita", "3.03": "lucro_bruto", "3.05": "ebit", "3.11": "lucro"},
          "BPA": {"1": "ativo", "1.01.01": "caixa", "1.01.02": "aplicacoes"},
          "BPP": {"2.01.04": "emprest_cp", "2.02.01": "emprest_lp", "2.03": "pl"}}


def cvm(raizes_anp):
    cad = csv_bytes(baixar("cvm_cad.csv", "https://dados.cvm.gov.br/dados/CIA_ABERTA/CAD/DADOS/cad_cia_aberta.csv"))
    cad["raiz"] = cad["CNPJ_CIA"].map(raiz)
    ativos = cad[cad["SIT"] == "ATIVO"].drop_duplicates("CNPJ_CIA")
    alvo = ativos[ativos["raiz"].isin(raizes_anp) | ativos["DENOM_SOCIAL"].fillna("").str.upper().str.contains("RAÍZEN ENERGIA|RAIZEN ENERGIA|SÃO MARTINHO|JALLES|CERRADINHO", regex=True)]
    cnpjs = set(alvo["CNPJ_CIA"])
    print("  CVM empresas:", list(alvo["DENOM_SOCIAL"]))
    fin = []
    hoje = dt.date.today().year
    for ano in range(2021, hoje + 1):
        try:
            z = zipfile.ZipFile(io.BytesIO(baixar(f"cvm_dfp_{ano}.zip", f"https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{ano}.zip", timeout=900)))
        except Exception as e:
            print("  DFP", ano, e); continue
        for dem, contas in CONTAS.items():
            arq = f"dfp_cia_aberta_{dem}_con_{ano}.csv"
            if arq not in z.namelist():
                continue
            df = csv_bytes(z.read(arq), sep=";")
            df = df[df["CNPJ_CIA"].isin(cnpjs) & (df["ORDEM_EXERC"] == "ÚLTIMO") & df["CD_CONTA"].isin(contas)]
            for _, x in df.iterrows():
                fin.append({"cnpj": x["CNPJ_CIA"], "nome": x["DENOM_CIA"], "fim": x["DT_FIM_EXERC"],
                            "conta": contas[x["CD_CONTA"]], "valor": num(x["VL_CONTA"]) * (1000 if x["ESCALA_MOEDA"] == "MIL" else 1)})
        # depreciação e amortização (DFC, linhas de ajuste com 'deprecia' no nome)
        arq = f"dfp_cia_aberta_DFC_MI_con_{ano}.csv"
        if arq in z.namelist():
            df = csv_bytes(z.read(arq), sep=";")
            ds = df["DS_CONTA"].fillna("")
            m_da = ds.str.contains("eprecia|xaust", case=False) | (ds.str.contains("mortiza", case=False) & ~ds.str.contains("capta|juros|empr|financ|d[ií]vida", case=False))
            df = df[df["CNPJ_CIA"].isin(cnpjs) & (df["ORDEM_EXERC"] == "ÚLTIMO") & df["CD_CONTA"].str.startswith("6.01.01.") & m_da]
            df = df.drop_duplicates(["CNPJ_CIA", "CD_CONTA"])
            for (c, fim, nome, esc), g in df.groupby(["CNPJ_CIA", "DT_FIM_EXERC", "DENOM_CIA", "ESCALA_MOEDA"]):
                fin.append({"cnpj": c, "nome": nome, "fim": fim, "conta": "da",
                            "valor": abs(sum(num(v) or 0 for v in g["VL_CONTA"])) * (1000 if esc == "MIL" else 1)})
    f = pd.DataFrame(fin)
    if f.empty:
        return []
    f = f.drop_duplicates(["cnpj", "fim", "conta"], keep="last")
    p = f.pivot_table(index=["cnpj", "nome", "fim"], columns="conta", values="valor", aggfunc="last").reset_index()
    out = []
    for _, x in p.iterrows():
        g = lambda k: (None if k not in x or pd.isna(x[k]) else float(x[k]))
        divida = (g("emprest_cp") or 0) + (g("emprest_lp") or 0)
        caixa = (g("caixa") or 0) + (g("aplicacoes") or 0)
        ebitda = (g("ebit") or 0) + (g("da") or 0) if g("ebit") is not None else None
        fim = x["fim"]
        safra = f"{int(fim[:4])-1}/{fim[2:4]}" if fim[5:7] in ("03", "04", "05", "06") else fim[:4]
        out.append({"raiz": raiz(x["cnpj"]), "nome": x["nome"], "fim": fim, "periodo": safra,
                    "receita": g("receita"), "lucro_bruto": g("lucro_bruto"), "ebit": g("ebit"), "da": g("da"),
                    "ebitda": ebitda, "lucro": g("lucro"), "ativo": g("ativo"), "pl": g("pl"),
                    "divida_bruta": divida, "caixa": caixa, "divida_liquida": divida - caixa})
    out.sort(key=lambda r: (r["raiz"], r["fim"]))
    return out


def cvm_ofertas(raizes_anp, nomes_fortes):
    try:
        b = baixar("cvm_ofertas.zip", "https://dados.cvm.gov.br/dados/OFERTA/DISTRIB/DADOS/oferta_distribuicao.zip", timeout=600)
    except Exception as e:
        aviso(f"CVM ofertas: {e}"); return []
    z = zipfile.ZipFile(io.BytesIO(b))
    out = []
    for n in z.namelist():
        if not n.endswith(".csv"):
            continue
        df = csv_bytes(z.read(n))
        cols = {c.lower(): c for c in df.columns}
        print(f"  ofertas {n}: {len(df)} linhas; colunas {list(df.columns)[:40]}")
        ccnpj = [c for c in df.columns if "cnpj" in c.lower() and "emissor" in c.lower()]
        cnome = [c for c in df.columns if "nome" in c.lower() and "emissor" in c.lower()]
        cvalor = [c for c in df.columns if re.search(r"valor.*total|valor_total|vl_total", c, re.I)]
        # várias colunas de data; usa a primeira preenchida, nesta ordem (Data_Abertura_Processo vem vazia nas ofertas dispensadas)
        ordem = ["Data_Registro_Oferta", "Data_Registro", "Data_Inicio_Oferta", "Data_Emissao", "Data_requerimento", "Data_Protocolo", "Data_Abertura_Processo", "Data_Inicio"]
        cdata = [c for c in ordem if c in df.columns]
        ctipo = [c for c in df.columns if re.search(r"tipo.*ativo|valor_mobiliario|tipo_valor", c, re.I)]
        if not ccnpj:
            continue
        r = df[ccnpj[0]].map(raiz)
        m = r.isin(raizes_anp)
        # CRA: o emissor é a securitizadora; procuramos o nome da usina no texto da oferta
        texto = df.fillna("").astype(str).agg(" ".join, axis=1).map(norm)
        agro = df[ctipo[0]].fillna("").str.upper().str.contains("AGRONEG|CRA|CDCA|PRODUTO RURAL", regex=True) if ctipo else pd.Series(False, index=df.index)
        for nome, rz in nomes_fortes:
            m = m | (agro & texto.str.contains(r"\b" + nome + r"\b", regex=True))
        sel = df[m]
        for i, x in sel.iterrows():
            rz = raiz(x[ccnpj[0]])
            if rz not in raizes_anp:
                for nome, rr in nomes_fortes:
                    if re.search(r"\b" + nome + r"\b", texto[i]):
                        rz = rr; break
            out.append({"raiz": rz, "emissor": x[cnome[0]] if cnome else "", "tipo": x[ctipo[0]] if ctipo else "",
                        "valor": num(x[cvalor[0]]) if cvalor else None, "data": next((str(x[c])[:10] for c in cdata if pd.notna(x[c]) and str(x[c]).strip() not in ("", "nan")), ""),
                        "arquivo": n})
    vistos, unicas = set(), []
    for o in out:
        k = (o["raiz"], str(o["tipo"]).upper()[:10], o["valor"], o["data"])
        if k not in vistos:
            vistos.add(k); unicas.append(o)
    out = unicas
    print(f"  ofertas do setor: {len(out)}")
    return out


# ------------------------------------------------------------------ BNDES
BNDES_URL = "https://dadosabertos.bndes.gov.br/dataset/10e21ad1-568e-45e5-a8af-43f2c05ef1a2/resource/6f56b78c-510f-44b6-8274-78a5b7e931f4/download/operacoes-financiamento-operacoes-nao-automaticas.csv"
CNAE_SETOR = r"^(C1071|C1072|C1931|A0113|D3511584)"


def bndes(raizes_anp):
    url = BNDES_URL
    if not LOCAL:
        try:
            r = S.get("https://dadosabertos.bndes.gov.br/api/3/action/package_show?id=operacoes-financiamento", timeout=60)
            for res in r.json()["result"]["resources"]:
                if res.get("format", "").upper() == "CSV" and "nao-automaticas" in res.get("url", ""):
                    url = res["url"]
        except Exception as e:
            print("  CKAN", e)
    df = csv_bytes(baixar("bndes_nao_automaticas.csv", url, timeout=900))
    df["raiz"] = df["cnpj"].map(raiz)
    sel = df[df["subsetor_cnae_codigo"].fillna("").str.match(CNAE_SETOR) | df["raiz"].isin(raizes_anp)].copy()
    sel["contratado"] = sel["valor_contratado_reais"].map(num)
    sel["desembolsado"] = sel["valor_desembolsado_reais"].map(num)
    sel["ano"] = sel["data_da_contratacao"].str[:4].astype(int)
    ops = []
    for _, x in sel.iterrows():
        ops.append({"raiz": x["raiz"], "cliente": x["cliente"], "uf": x["uf"], "mun": x["municipio"], "data": x["data_da_contratacao"][:10],
                    "contratado": x["contratado"], "desembolsado": x["desembolsado"], "custo": x["custo_financeiro"], "juros": num(x["juros"]),
                    "carencia": num(x["prazo_carencia_meses"]), "amort": num(x["prazo_amortizacao_meses"]), "produto": x["produto"],
                    "fonte": x["fonte_de_recurso_desembolsos"], "subsetor": (x["subsetor_cnae_nome"] or "").title(),
                    "projeto": str(x["descricao_do_projeto"])[:220], "situacao": x["situacao_do_contrato"], "porte": x["porte_do_cliente"]})
    print(f"  BNDES: {len(ops)} operações do setor")
    return ops


# ------------------------------------------------------------------ CNPJ
def cadastro(raizes_cnpj):
    p = D / "cnpj_cache.json"
    cache = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    novos = 0
    for rz, cnpj_exemplo in raizes_cnpj.items():
        if rz in cache or LOCAL:
            continue
        matriz = dv_cnpj(rz + "0001")
        for alvo in (matriz, cnpj_exemplo):
            try:
                r = S.get("https://brasilapi.com.br/api/cnpj/v1/" + alvo, timeout=40)
                if r.status_code == 200:
                    j = r.json()
                    cache[rz] = {k: j.get(k) for k in ("razao_social", "nome_fantasia", "municipio", "uf", "cnae_fiscal", "cnae_fiscal_descricao",
                                                         "porte", "capital_social", "data_inicio_atividade", "descricao_situacao_cadastral",
                                                         "natureza_juridica", "descricao_identificador_matriz_filial")}
                    novos += 1
                    break
                if r.status_code == 429:
                    time.sleep(20)
            except Exception as e:
                print("  cnpj", alvo, e)
            time.sleep(0.6)
    p.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"  CNPJ: {len(cache)} no cache ({novos} novos)")
    return cache


# ------------------------------------------------------------------ MONTAGEM
def main():
    ant = anterior()
    cap, mp, pr, forn = anp()
    mun = municipios()
    ult = max(cap["ym"])
    print("  ANP último mês:", ult)

    # unidades = CNPJ (estabelecimento) no último mês
    u = cap[cap["ym"] == ult].copy()
    u["raiz"] = u["cnpj"].str[:8]
    u["chave"] = u["municipio"].map(norm) + "|" + u["uf"]
    u = u.merge(mun[["chave", "codigo_ibge", "nome", "latitude", "longitude"]], on="chave", how="left")
    sem = u[u["latitude"].isna()]
    if len(sem):
        aviso(f"{len(sem)} usinas sem coordenada: {list(sem['municipio'] + '/' + sem['uf'])}")
    u["tipo"] = u["razao"].map(lambda r: "milho" if re.search(MILHO, norm(r)) else "cana")
    u["grupo"] = u["razao"].map(grupo_de)
    u["flex"] = [eh_flex(r, m) for r, m in zip(u["razao"], u["municipio"])]

    # histórico anual de capacidade por unidade (dezembro de cada ano + último mês)
    marcos = sorted({y + "-12" for y in cap["ym"].str[:4].unique() if y + "-12" in set(cap["ym"])} | {ult})
    hist = cap[cap["ym"].isin(marcos)].pivot_table(index="cnpj", columns="ym", values="total", aggfunc="sum").fillna(0)
    primeira = cap.groupby("cnpj")["ym"].min()

    # Comex por município
    anos = list(range(2019, dt.date.today().year + 1))
    cx = comex(anos)
    if cx.empty and ant.get("comex"):
        aviso("Comex indisponível: mantendo dados anteriores")
    cx_ate = comex_meses()

    usinas = []
    for _, x in u.iterrows():
        usinas.append({"cnpj": x["cnpj"], "raiz": x["raiz"], "razao": x["razao"].strip(), "grupo": x["grupo"], "tipo": x["tipo"],
                       "mun": (x["nome"] if isinstance(x["nome"], str) else x["municipio"].title()), "uf": x["uf"], "ibge": x["codigo_ibge"] if isinstance(x["codigo_ibge"], str) else None,
                       "lat": None if pd.isna(x["latitude"]) else round(x["latitude"], 4), "lon": None if pd.isna(x["longitude"]) else round(x["longitude"], 4),
                       "anidro": x["anidro"], "hidratado": x["hidratado"], "cap": x["total"],
                       "hist": [float(hist.loc[x["cnpj"], m]) if x["cnpj"] in hist.index else 0 for m in marcos],
                       "desde": primeira.get(x["cnpj"]), "rj": bool(re.search(r"RECUPERA", norm(x["razao"]))), "flex": bool(x["flex"])})

    # MAPA: tipo de produção das usinas da ANP + usinas só de açúcar (fora da ANP)
    mp_df = mapa()
    mapa_info = {}
    if mp_df is not None:
        prod = dict(zip(mp_df["cnpj"], mp_df["producao"].fillna("")))
        for us in usinas:
            us["mapa"] = prod.get(us["cnpj"])
        anp_cnpjs = {us["cnpj"] for us in usinas}
        so_acucar = mp_df[(mp_df["producao"] == "Açúcar") & ~mp_df["cnpj"].isin(anp_cnpjs)]
        mun_uf = mun.groupby("uf")
        for _, x in so_acucar.iterrows():
            ch = norm(x["cidade"]) + "|" + x["uf"]
            achou = mun[mun["chave"] == ch]
            if achou.empty:   # nome cortado no relatório (ex.: "Santo Antônio do")
                achou = mun[(mun["uf"] == x["uf"]) & mun["chave"].str.startswith(norm(x["cidade"]))]
            mm = achou.iloc[0] if len(achou) else None
            usinas.append({"cnpj": x["cnpj"], "raiz": x["cnpj"][:8], "razao": str(x["razao"]).strip(), "grupo": grupo_de(x["razao"]), "tipo": "acucar",
                           "mun": mm["nome"] if mm is not None else str(x["cidade"]).title(), "uf": x["uf"], "ibge": mm["codigo_ibge"] if mm is not None else None,
                           "lat": round(mm["latitude"], 4) if mm is not None else None, "lon": round(mm["longitude"], 4) if mm is not None else None,
                           "anidro": 0, "hidratado": 0, "cap": 0, "hist": [0] * len(marcos), "desde": None, "rj": bool(re.search(r"RECUPERA", norm(x["razao"]))),
                           "mapa": "Açúcar", "fantasia": str(x["fantasia"]).strip(), "fonte": "MAPA", "flex": False})
        mapa_info = {"arquivo": mp_df.attrs.get("arquivo"), "data": mp_df.attrs.get("data"), "total": len(mp_df),
                     "na_anp": int(mp_df["cnpj"].isin(anp_cnpjs).sum()), "so_acucar": len(so_acucar),
                     "por_tipo": mp_df["producao"].fillna("não informado").value_counts().to_dict()}
        print(f"  MAPA: {len(so_acucar)} usinas só de açúcar incluídas")

    # exportação atribuída à cidade da usina (rateio pela capacidade de cana quando há mais de uma)
    cx_mun = {}
    if not cx.empty:
        for (ch, ano, sh4), g in cx.groupby(["chave", "ano", "sh4"]):
            cx_mun.setdefault(ch, {}).setdefault(str(ano), {})[sh4] = [round(g["fob"].sum()), round(g["kg"].sum())]
    por_cidade = {}
    for us in usinas:
        ch = norm(us["mun"]) + "|" + us["uf"]
        us["chave"] = ch
        por_cidade.setdefault(ch, []).append(us)
    for ch, lst in por_cidade.items():
        tot = sum(x["cap"] for x in lst if x["tipo"] == "cana") or sum(x["cap"] for x in lst) or 1
        acu = [y for y in lst if y["tipo"] in ("cana", "acucar")]
        for x in lst:
            if any(y["tipo"] == "acucar" for y in lst):
                peso = (1 / len(acu)) if x in acu else 0
            elif sum(y["cap"] for y in lst) == 0:
                peso = 1 / len(lst)
            elif any(y["tipo"] == "cana" for y in lst):
                peso = (x["cap"] if x["tipo"] == "cana" else 0) / tot
            else:
                peso = x["cap"] / tot
            x["divide_cidade"] = len(lst)
            x["peso_export"] = round(peso, 4)

    # empresas (CNPJ raiz)
    forn_map = {} if forn is None else forn.groupby("raiz")["anidro_vendido"].sum().to_dict()
    # fornecedor com CNPJ fora do ranking mas do mesmo grupo (ex.: FS Comercializadora, Raízen Caarapó):
    # soma na empresa de maior capacidade do grupo e guarda de onde veio
    forn_via = {}
    if forn is not None:
        raizes_us = {us["raiz"] for us in usinas}
        maior = {}
        for us in usinas:
            g = us["grupo"]; tot_r = sum(x["cap"] for x in usinas if x["raiz"] == us["raiz"])
            if g not in maior or tot_r > maior[g][1]:
                maior[g] = (us["raiz"], tot_r)
        for _, f in forn[~forn["raiz"].isin(raizes_us)].iterrows():
            g = grupo_de(f["razao"])
            if g in maior and f["anidro_vendido"] == f["anidro_vendido"]:
                rz = maior[g][0]
                forn_map[rz] = (forn_map.get(rz) or 0) + f["anidro_vendido"]
                forn_via.setdefault(rz, []).append(f["razao"])
    ano_forn = None if forn is None else forn.attrs.get("ano")
    emp = {}
    for us in usinas:
        e = emp.setdefault(us["raiz"], {"raiz": us["raiz"], "nome": us["razao"], "grupo": us["grupo"], "unidades": 0, "ufs": set(),
                                        "cap": 0, "anidro": 0, "hidratado": 0, "tipo": set(), "rj": False, "cnpjs": [], "hist": [0] * len(marcos)})
        e["unidades"] += 1; e["ufs"].add(us["uf"]); e["cap"] += us["cap"]; e["anidro"] += us["anidro"]; e["hidratado"] += us["hidratado"]
        e["tipo"].add(us["tipo"]); e["rj"] = e["rj"] or us["rj"]; e["cnpjs"].append(us["cnpj"])
        e["hist"] = [a + b for a, b in zip(e["hist"], us["hist"])]
    ultimo_ano_cx = str(max(cx["ano"])) if not cx.empty else None
    ano_cheio_cx = str(max(a for a in cx["ano"].unique() if (cx_ate is None or str(a) < cx_ate[:4]) )) if not cx.empty else None
    for e in emp.values():
        t = e["tipo"] - {"acucar"} if e["tipo"] - {"acucar"} else e["tipo"]
        e["so_acucar"] = sum(1 for u in usinas if u["raiz"] == e["raiz"] and u["tipo"] == "acucar")
        e["ufs"] = sorted(e["ufs"]); e["tipo"] = "misto" if len(t) > 1 else next(iter(t))
        e["anidro_vendido"] = forn_map.get(e["raiz"])
        e["anidro_via"] = forn_via.get(e["raiz"])
        exp = {}
        for us in usinas:
            if us["raiz"] != e["raiz"]:
                continue
            for ano, d in cx_mun.get(us["chave"], {}).items():
                a = exp.setdefault(ano, {"acucar": 0, "etanol": 0, "acucar_kg": 0})
                if "1701" in d:
                    a["acucar"] += d["1701"][0] * us["peso_export"]; a["acucar_kg"] += d["1701"][1] * us["peso_export"]
                if "2207" in d:
                    a["etanol"] += d["2207"][0] * us["peso_export"]
        e["export"] = {a: {k: round(v) for k, v in d.items()} for a, d in exp.items()}

    raizes = set(emp)
    exemplos = {e["raiz"]: e["cnpjs"][0] for e in emp.values()}

    # CVM
    try:
        fin = cvm(raizes)
    except Exception as ex:
        aviso(f"CVM balanços: {ex}"); fin = ant.get("financas", [])
    # BNDES
    try:
        ops = bndes(raizes)
    except Exception as ex:
        aviso(f"BNDES: {ex}"); ops = ant.get("bndes", [])
    # ofertas CVM (debêntures/CRA)
    nomes_fortes = []
    for e in sorted(emp.values(), key=lambda e: -e["cap"])[:80]:
        n = norm(e["grupo"])
        if len(n) >= 6 and n not in ("USINA", "DESTILARIA"):
            nomes_fortes.append((n, e["raiz"]))
    try:
        ofertas = cvm_ofertas(raizes, nomes_fortes)
    except Exception as ex:
        aviso(f"CVM ofertas: {ex}"); ofertas = ant.get("ofertas", [])
    # preços nos postos (simulador da reforma)
    try:
        pr_postos = precos()
    except Exception as ex:
        aviso(f"Preços ANP: {ex}"); pr_postos = ant.get("precos", {})
    # cadastro
    try:
        cad = cadastro(exemplos)
    except Exception as ex:
        aviso(f"CNPJ: {ex}"); cad = {}

    for e in emp.values():
        c = cad.get(e["raiz"]) or {}
        e["capital_social"] = c.get("capital_social"); e["inicio"] = c.get("data_inicio_atividade"); e["porte"] = c.get("porte")
        e["sede"] = (c.get("municipio") or "").title() + ("/" + c["uf"] if c.get("uf") else "")
        e["situacao"] = c.get("descricao_situacao_cadastral")
        f = [r for r in fin if r["raiz"] == e["raiz"]]
        e["receita"] = f[-1]["receita"] if f else None
        e["receita_periodo"] = f[-1]["periodo"] if f else None
        b = [o for o in ops if o["raiz"] == e["raiz"]]
        e["bndes_contratado"] = sum(o["contratado"] or 0 for o in b)
        e["bndes_ops"] = len(b)
        e["bndes_ult"] = max((o["data"] for o in b), default=None)
        e["ofertas"] = len([o for o in ofertas if o["raiz"] == e["raiz"]])
        del e["cnpjs"]

    empresas = sorted(emp.values(), key=lambda e: -e["cap"])
    for i, e in enumerate(empresas, 1):
        e["pos"] = i

    # séries agregadas
    serie_cap = cap.assign(tipo=cap["razao"].map(lambda r: "milho" if re.search(MILHO, norm(r)) else "cana")) \
        .groupby(["ym", "tipo"]).agg(cap=("total", "sum"), n=("cnpj", "nunique")).reset_index()
    sc = {}
    for _, x in serie_cap.iterrows():
        sc.setdefault(x["ym"], {"ym": x["ym"]})[x["tipo"]] = round(x["cap"]); sc[x["ym"]]["n_" + x["tipo"]] = int(x["n"])
    cap_uf = cap[cap["ym"].isin(marcos)].groupby(["ym", "uf"])["total"].sum().reset_index()
    prod = pr.groupby(["ym", "uf"])[["hidratado", "anidro"]].sum().reset_index()
    mat = mp.groupby(["ym", "uf", "produto"])["t"].sum().reset_index()
    # 2017 tem valores impossíveis no arquivo da ANP (ex.: SP com 296 mi t de cana só em jul/2017); começa em 2018
    mat = mat[mat["ym"] >= "2018-01"]

    comex_out = [] if cx.empty else cx.assign(fob=cx["fob"].round(), kg=cx["kg"].round()).to_dict("records")
    if cx.empty:
        comex_out = ant.get("comex", [])

    dados = {
        "gerado": dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).strftime("%d/%m/%Y %H:%M"),
        "anp_ultimo": ult, "marcos": marcos, "anidro_ano": ano_forn, "comex_ate": cx_ate, "comex_ano_cheio": ano_cheio_cx,
        "usinas": usinas, "empresas": empresas,
        "serie_cap": list(sc.values()),
        "cap_uf": cap_uf.round(0).to_dict("records"),
        "producao_uf": prod.round(0).to_dict("records"),
        "materia_prima": mat.round(0).to_dict("records"),
        "comex": comex_out,
        "financas": fin, "bndes": ops, "ofertas": ofertas, "mapa": mapa_info, "precos": pr_postos,
        "fin_divulgado": json.loads((D / "financas_divulgado.json").read_text(encoding="utf-8")) if (D / "financas_divulgado.json").exists() else {},
        "icms": json.loads((D / "icms_etanol.json").read_text(encoding="utf-8")) if (D / "icms_etanol.json").exists() else {},
        "fornecedores": [] if forn is None else forn.to_dict("records"),
        "avisos": AVISOS,
    }
    txt = json.dumps(dados, ensure_ascii=False, separators=(",", ":"), default=lambda o: None if pd.isna(o) else str(o))
    (D / "dados.json").write_text(txt, encoding="utf-8")
    (D / "dados.js").write_text("window.DADOS=" + txt + ";", encoding="utf-8")
    pd.DataFrame([{k: v for k, v in e.items() if k not in ("hist", "export")} for e in empresas]).to_csv(D / "ranking_empresas.csv", index=False, sep=";", decimal=",")
    pd.DataFrame([{k: v for k, v in x.items() if k != "hist"} for x in usinas]).to_csv(D / "usinas.csv", index=False, sep=";", decimal=",")
    print(f"OK: {len(usinas)} usinas, {len(empresas)} empresas, {len(fin)} balanços, {len(ops)} op. BNDES, {len(ofertas)} ofertas; {len(txt)/1e6:.2f} MB")
    if AVISOS:
        print("AVISOS:", *AVISOS, sep="\n - ")


if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()
    main()
