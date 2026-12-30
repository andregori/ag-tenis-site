"""Le a aba Jogos do Dados AT e gera docs/data.json (estatisticas por jogador, ano e piso).

Regras (as mesmas das artes do @ag_analisetenis):
- ATP Finals / quadra coberta de Turim ficam de fora;
- chave principal e qualificatorio contam;
- jogo so entra se tiver games por set e algum dado de saque.
Colunas (base 0): 0 data, 2/3 jogadores, 4 torneio, 5 piso, 6 rodada, 9-18 games por set,
19-38 aces/DF intercalados por set (aces P1,P2, DF P1,P2), 39-48 quebras convertidas por set.
"""
import datetime as dt
import json
import os
import sys
from collections import defaultdict

PISOS = ["Hard", "Saibro", "Grama"]
LARGURA = 107
ANOS_COM_JOGOS = 2
MAX_JOGOS_POR_JOGADOR = 25


def inteiro(x):
    try:
        return int(str(x).strip())
    except (ValueError, TypeError):
        return None


def data_texto(v):
    """Aceita 'dd/mm/aaaa' ou numero serial do Google Sheets."""
    if isinstance(v, (int, float)) and v > 30000:
        d = dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    return str(v)


def parse_linha(r):
    r = list(r) + [""] * (LARGURA - len(r))
    partes = data_texto(r[0]).split("/")
    if len(partes) != 3 or inteiro(partes[2]) is None:
        return None
    dia, mes, ano = (inteiro(p) for p in partes)
    if None in (dia, mes) or not r[2] or not r[3]:
        return None
    torneio, piso = str(r[4]), str(r[5])
    if torneio.startswith("ATP Finals") or piso not in PISOS:
        return None
    games = []
    for i in range(5):
        g1, g2 = inteiro(r[9 + 2 * i]), inteiro(r[10 + 2 * i])
        if g1 is None or g2 is None or g1 + g2 == 0:
            break
        games.append((g1, g2))
    if not games:
        return None
    ace1 = [inteiro(r[19 + 4 * i]) for i in range(len(games))]
    ace2 = [inteiro(r[20 + 4 * i]) for i in range(len(games))]
    if all(v is None for v in ace1 + ace2):
        return None

    def soma(lst):
        return sum(v for v in lst if v is not None)

    df1 = soma(inteiro(r[21 + 4 * i]) for i in range(len(games)))
    df2 = soma(inteiro(r[22 + 4 * i]) for i in range(len(games)))
    q1 = soma(inteiro(r[39 + 2 * i]) for i in range(len(games)))
    q2 = soma(inteiro(r[40 + 2 * i]) for i in range(len(games)))
    sets1 = sum(1 for a, b in games if a > b)
    sets2 = sum(1 for a, b in games if b > a)
    placar = " ".join(f"{a}-{b}" for a, b in games)
    return {
        "ano": ano, "data": f"{dia:02d}/{mes:02d}", "ord": ano * 10000 + mes * 100 + dia,
        "p1": str(r[2]), "p2": str(r[3]), "torneio": torneio, "piso": piso, "rod": str(r[6]),
        "sets": len(games), "placar": placar, "s1": sets1, "s2": sets2,
        "a1": soma(ace1), "a2": soma(ace2), "df1": df1, "df2": df2, "q1": q1, "q2": q2,
    }


def calcular(linhas):
    jogos = [j for j in (parse_linha(r) for r in linhas) if j]
    anos = sorted({j["ano"] for j in jogos}, reverse=True)
    acc = defaultdict(lambda: defaultdict(lambda: {p: [0, 0, 0, 0, 0] for p in PISOS}))
    circ = defaultdict(lambda: {p: [0, 0, 0, 0, 0] for p in PISOS})
    hist = defaultdict(lambda: defaultdict(list))
    for j in jogos:
        for lado in (1, 2):
            nome = j["p1"] if lado == 1 else j["p2"]
            opp = j["p2"] if lado == 1 else j["p1"]
            a, d, q = j[f"a{lado}"], j[f"df{lado}"], j[f"q{lado}"]
            v = acc[j["ano"]][nome][j["piso"]]
            v[0] += 1
            v[1] += j["sets"]
            v[2] += a
            v[3] += d
            v[4] += q
            c = circ[j["ano"]][j["piso"]]
            c[0] += 1
            c[1] += j["sets"]
            c[2] += a
            c[3] += d
            c[4] += q
            if j["ano"] in anos[:ANOS_COM_JOGOS]:
                venceu = j[f"s{lado}"] > j[f"s{3 - lado}"]
                placar = j["placar"] if lado == 1 else " ".join(
                    "-".join(reversed(s.split("-"))) for s in j["placar"].split())
                hist[j["ano"]][nome].append(
                    [j["ord"], j["data"], j["torneio"], j["rod"], j["piso"], opp, placar, int(venceu), a, d, q])
    saida = {
        "atualizado": dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).strftime("%d/%m/%Y %H:%M"),
        "anos": anos, "circuito": {}, "jogadores": {}, "jogos": {},
    }
    for ano in anos:
        saida["circuito"][str(ano)] = circ[ano]
        saida["jogadores"][str(ano)] = sorted(
            ({"n": n, **{p: v[p] for p in PISOS}} for n, v in acc[ano].items()), key=lambda x: x["n"])
        if ano in hist:
            saida["jogos"][str(ano)] = {
                n: sorted(lst, reverse=True)[:MAX_JOGOS_POR_JOGADOR] for n, lst in hist[ano].items()}
    return saida


def main():
    if len(sys.argv) > 1:
        linhas = json.load(open(sys.argv[1], encoding="utf-8"))
    else:
        import gspread
        from google.oauth2.service_account import Credentials
        cred = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
        gc = gspread.authorize(Credentials.from_service_account_info(
            cred, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"]))
        ws = gc.open_by_key("1OK4gPGcbSurF6WiPX0Qs6B2uCvblU9x3Ok7z2QZvT9s").worksheet("Jogos")
        linhas = ws.get("A3:DC")
        print("linhas lidas da planilha:", len(linhas))
    dados = calcular(linhas)
    if not dados["anos"]:
        print("ERRO: nenhum jogo valido encontrado; data.json nao foi alterado")
        sys.exit(1)
    os.makedirs("docs", exist_ok=True)
    with open("docs/data.json", "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
    print("jogadores por ano:", {a: len(dados["jogadores"][str(a)]) for a in dados["anos"]})


if __name__ == "__main__":
    main()
