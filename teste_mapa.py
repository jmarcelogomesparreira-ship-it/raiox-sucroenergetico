import re, requests
from urllib.parse import urljoin
from pathlib import Path
O = Path("dados/teste_mapa"); O.mkdir(parents=True, exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
log = []
def L(t): print(t); log.append(t)
urls = ["http://sistemasweb4.agricultura.gov.br/sapcana/downloadBaseCompletaInstituicao.action?sgJAASAplicacaoPrincipal=sapcana",
        "https://sistemasweb4.agricultura.gov.br/sapcana/downloadBaseCompletaInstituicao.action?sgJAASAplicacaoPrincipal=sapcana",
        "http://sistemasweb4.agricultura.gov.br/sapcana/downloadBaseCompletaInstituicao.action",
        "http://sistemasweb4.agricultura.gov.br/sapcana/consultarInstituicao.action"]
for u in urls:
    try:
        r = S.get(u, timeout=90, verify=False, allow_redirects=True)
        L(f"{u} -> {r.status_code} {r.headers.get('content-type')} {len(r.content)} bytes; final {r.url}")
        n = re.sub(r"\W+", "_", u)[-60:]
        (O / (n + ".bin")).write_bytes(r.content[:5_000_000])
    except Exception as e:
        L(f"{u} -> ERRO {e}")
pags = ["https://www.gov.br/agricultura/pt-br/assuntos/sustentabilidade/agroenergia",
        "https://www.gov.br/agricultura/pt-br/assuntos/sustentabilidade/agroenergia/orientacoes-tecnicas",
        "https://www.gov.br/agricultura/pt-br/assuntos/sustentabilidade/agroenergia/acompanhamento-da-producao-sucroalcooleira"]
for p in pags:
    try:
        r = S.get(p, timeout=60)
        hs = sorted(set(urljoin(p, h) for h in re.findall(r'href="([^"]+)"', r.text)))
        sel = [h for h in hs if re.search(r"unidade|usina|relac|cadastr|instituic|sapcana|produtora", h, re.I)]
        L(f"\n{p} -> {r.status_code}; links relevantes:"); [L("  " + h) for h in sel]
    except Exception as e:
        L(f"{p} ERRO {e}")
(O / "RELATORIO.txt").write_text("\n".join(log), encoding="utf-8")
