#!/usr/bin/env python3
"""Atualiza site/cardapio.json a partir dos PDFs semanais publicados em ru.unb.br.

Uso:  python scripts/atualizar_cardapio.py            (baixa e atualiza)
      python scripts/atualizar_cardapio.py arquivo.pdf [url_do_pdf]   (lê um PDF local, para testar)
Requer: pip install pdfplumber
"""
import io, json, os, re, sys, datetime as dt
import urllib.request
import urllib.parse

BASE = "https://ru.unb.br"
FONTE = BASE + "/cardapio-refeitorio/"
TITULOS = {"darcy": "Cardápio Darcy Ribeiro", "ceilandia": "Cardápio Ceilândia", "gama": "Cardápio Gama", "planaltina": "Cardápio Planaltina", "fazenda": "Cardápio Fazenda Água Limpa"}
SAIDA = os.path.join(os.path.dirname(__file__), "..", "site", "cardapio.json")
UNIDADES = {  # prefixo do nome do arquivo -> (id, nome)
    "darcy": ("darcy-ribeiro", "Darcy Ribeiro"),
    "executivo": ("executivo", "Restaurante Executivo"),
    "ceilandia": ("ceilandia", "Ceilândia (FCTS)"),
    "fcts": ("ceilandia", "Ceilândia (FCTS)"),
    "gama": ("gama", "Gama (FCTE)"),
    "fcte": ("gama", "Gama (FCTE)"),
    "planaltina": ("planaltina", "Planaltina (FUP)"),
    "fup": ("planaltina", "Planaltina (FUP)"),
    "fal": ("fal", "Fazenda Água Limpa (FAL)"),
    "fazenda": ("fal", "Fazenda Água Limpa (FAL)"),
}
REFEICOES = [("cafe", "Café da manhã", "café da manhã"), ("almoco", "Almoço", "almoço"), ("jantar", "Jantar", "jantar")]
DATA = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
ARQ = re.compile(r"(?P<u>.+?)-Semana-(?P<n>\d+)-(?P<d1>\d{1,2})-(?P<m1>\d{1,2})-a-(?P<d2>\d{1,2})-(?P<m2>\d{1,2})", re.I)


def baixar(url, binario=False):
    req = urllib.request.Request(url, headers={"User-Agent": "painel-unb-cardapio/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        dados = r.read()
    return dados if binario else dados.decode("utf-8", "replace")


def descobrir_na_pagina(html):
    """Lê a página oficial: cada unidade tem um título (h2-h5) seguido dos links dos PDFs.
    Devolve [(url, unidade)] com os 2 PDFs mais recentes de cada unidade."""
    def txt(x):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", x.replace("&nbsp;", " ").replace("&amp;", "&"))).strip()
    titulos = list(re.finditer(r"<h[2-5][^>]*>([\s\S]*?)</h[2-5]>", html, re.I))
    achados = []
    for chave, titulo in TITULOS.items():
        i = next((k for k, t in enumerate(titulos) if titulo.lower() in txt(t.group(1)).lower()), None)
        if i is None:
            continue
        ini = titulos[i].end()
        fim = titulos[i + 1].start() if i + 1 < len(titulos) else len(html)
        links = []
        for m in re.finditer(r"""<a\b[^>]*href=["']([^"']+)["'][^>]*>([\s\S]*?)</a>""", html[ini:fim], re.I):
            url = urllib.parse.urljoin(FONTE, m.group(1))
            if not re.search(r"\.pdf(?:$|\?)", url, re.I) or urllib.parse.urlparse(url).hostname not in ("ru.unb.br", "www.ru.unb.br"):
                continue
            rot = txt(m.group(2))
            if re.search(r"ISM\s*[–-]", rot, re.I) or ARQ.search(os.path.basename(url)):
                d = re.search(r"(\d{1,2})/(\d{1,2})", rot)
                links.append(((int(d.group(2)), int(d.group(1))) if d else (0, 0), url))
        uni = UNIDADES[chave]
        for _, url in sorted(links, reverse=True)[:2]:
            achados.append((url, uni))
    return achados


def listar_pdfs():
    achados = {}
    try:
        for url, uni in descobrir_na_pagina(baixar(FONTE)):
            achados[url] = uni
    except Exception as e:
        print(f"  (página {FONTE}: {e})")
    if not achados:  # plano B: API de mídia do WordPress
        for pagina in range(1, 4):
            try:
                j = json.loads(baixar(f"{BASE}/wp-json/wp/v2/media?per_page=100&mime_type=application/pdf&orderby=date&order=desc&page={pagina}"))
                for m in j:
                    u = m.get("source_url", "")
                    if ARQ.search(os.path.basename(u)):
                        achados[u] = None
            except Exception as e:
                print(f"  (api de mídia, página {pagina}: {e})")
                break
    return sorted(achados.items())


def unidade_do_arquivo(url):
    m = ARQ.search(os.path.basename(url))
    if not m:
        return None
    pref = re.sub(r"[^a-z]", "", m.group("u").lower().split("-")[0])
    for k, v in UNIDADES.items():
        if pref.startswith(k):
            return v
    return None


def limpar(c):
    return re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip()


def itens(c):
    return [x.strip() for x in re.split(r"\s*\|\s*", c) if x.strip()]


def refeicao_da_pagina(texto):
    t = texto.lower()
    pos = [(t.find(p), k) for k, _, p in REFEICOES if p in t]
    return min(pos)[1] if pos else None


def tabelas(page):
    tabs = page.extract_tables()
    if not any(len(t) > 3 for t in tabs):
        tabs = page.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})
    return tabs


def ler_pdf(dados):
    """Devolve {refeicao: {iso: [{"r": rótulo, "i": [itens]}]}} e avisos."""
    saida, avisos = {}, []
    import pdfplumber
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        for n, page in enumerate(pdf.pages, 1):
            ref = refeicao_da_pagina(page.extract_text() or "")
            for tb in tabelas(page):
                cab = next((r for r in tb if r and sum(1 for c in r if c and DATA.search(c)) >= 3), None)
                if not cab or not ref:
                    continue
                idx = [i for i, c in enumerate(cab) if c and DATA.search(c)]
                datas = []
                for i in idx:
                    d, m, a = DATA.search(cab[i]).groups()
                    datas.append(f"{a}-{int(m):02d}-{int(d):02d}")
                dias = {d: [] for d in datas}
                for r in tb[tb.index(cab) + 1:]:
                    rot = limpar(r[0]) if r else ""
                    rot = re.sub(r"OVO\s+LACTO", "OVOLACTO", rot)
                    if not rot or rot.upper().startswith("COMPOSI"):
                        continue
                    ultimo = ""
                    for i, d in zip(idx, datas):
                        bruto = r[i] if i < len(r) else None
                        if bruto is None:  # célula mesclada: repete a anterior
                            txt = ultimo
                        else:
                            txt = limpar(bruto)
                            ultimo = txt
                        if txt:
                            dias[d].append({"r": rot, "i": itens(txt)})
                if sum(len(v) for v in dias.values()) < 10:
                    avisos.append(f"página {n}: tabela com poucas linhas, ignorada")
                    continue
                saida.setdefault(ref, {}).update(dias)
    return saida, avisos


def montar_semana(url, dados, uni=None):
    uni = uni or unidade_do_arquivo(url)
    if not uni:
        return None, ["nome de arquivo não reconhecido"]
    lido, avisos = ler_pdf(dados)
    if not lido:
        return None, avisos + ["nenhuma tabela reconhecida"]
    todas = sorted({d for r in lido.values() for d in r})
    sem = {"unidade": uni[0], "nome": uni[1], "inicio": todas[0], "fim": todas[-1], "pdf": url, "origem": "automatico", "refeicoes": {}}
    for k, nome, _ in REFEICOES:
        if k in lido:
            sem["refeicoes"][k] = {"nome": nome, "dias": lido[k]}
    return sem, avisos


def mesclar(existente, novas, hoje=None):
    hoje = hoje or dt.date.today()
    por_pdf = {s["pdf"]: s for s in existente.get("semanas", [])}
    for s in novas:
        por_pdf[s["pdf"]] = s
    semanas = sorted(por_pdf.values(), key=lambda s: (s["unidade"], s["inicio"]))
    limite = (hoje - dt.timedelta(days=35)).isoformat()
    mant = []
    for u in {s["unidade"] for s in semanas}:
        da_unidade = [s for s in semanas if s["unidade"] == u]
        recentes = [s for s in da_unidade if s["fim"] >= limite]
        mant += recentes or da_unidade[-1:]
    return {"atualizado_em": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "semanas": sorted(mant, key=lambda s: (s["unidade"], s["inicio"]))}


def main():
    existente = {}
    if os.path.exists(SAIDA):
        existente = json.load(open(SAIDA, encoding="utf-8"))
    novas = []
    if len(sys.argv) > 1:
        url = sys.argv[2] if len(sys.argv) > 2 else os.path.basename(sys.argv[1])
        s, av = montar_semana(url, open(sys.argv[1], "rb").read())
        print(av)
        if s:
            novas.append(s)
    else:
        urls = listar_pdfs()
        print(f"{len(urls)} PDF(s) de cardápio encontrados")
        for u, un in urls:
            print("  -", un[0] if un else "?", os.path.basename(u))
        conhecidos = {s["pdf"] for s in existente.get("semanas", []) if s.get("origem") == "automatico"}
        for u, un in urls[-30:]:
            if u in conhecidos:
                continue
            try:
                s, av = montar_semana(u, baixar(u, True), un)
            except Exception as e:
                print(f"ERRO em {u}: {e}")
                continue
            print(("OK   " if s else "FALHA") + f" {os.path.basename(u)} {av if av else ''}")
            if s:
                novas.append(s)
    if not novas and existente:
        print("nada novo; mantendo o arquivo atual")
        return
    novo = mesclar(existente, novas)
    json.dump(novo, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"gravado {os.path.normpath(SAIDA)}: {len(novo['semanas'])} semana(s)")


if __name__ == "__main__":
    main()
