import csv, io, json, math, re, time, unicodedata
from collections import Counter
import boto3
from botocore.exceptions import ClientError

BUCKET = "horizonte-tech-alessandra-boff-2026"
REGION = "us-east-1"
THRESHOLD = 0.20
MODEL_CANDIDATES = ["amazon.nova-pro-v1:0", "us.amazon.nova-pro-v1:0"]

s3 = boto3.client("s3", region_name=REGION)
bedrock = boto3.client("bedrock-runtime", region_name=REGION)

STOPWORDS = {
    "a","o","as","os","um","uma","uns","umas","de","do","da","dos","das",
    "em","no","na","nos","nas","por","pelo","pela","pelos","pelas","para",
    "com","sem","sob","sobre","que","qual","quais","quando","onde","como",
    "quanto","quantos","quanta","quantas","e","ou","se","mas","nao","sim",
    "eu","me","meu","minha","meus","minhas","voce","seu","sua","seus","suas",
    "ele","ela","isso","isto","esse","essa","este","esta","ao","aos","ser",
    "estar","ter","haver","pode","posso","devo","deve","fazer","acontece",
    "fica","sao","foi","era","tem","ha","ate","apos","empresa","politica"
}

PERGUNTAS = [
    ("P01", "Com quantos dias de antecedência devo solicitar minhas férias?"),
    ("P02", "Quantos dias por semana posso trabalhar de forma remota?"),
    ("P03", "Qual é o valor do vale-refeição por dia?"),
    ("P04", "Qual é o prazo para enviar uma nota fiscal de reembolso?"),
    ("P05", "Qual é o tamanho mínimo da senha corporativa?"),
    ("P06", "Em quais meses acontece a avaliação de desempenho?"),
    ("P07", "Em quantos dias devo devolver o notebook após o desligamento?"),
    ("P08", "Posso colocar dados de clientes em uma ferramenta de inteligência artificial externa?"),
    ("P09", "Qual é o orçamento anual de treinamento por colaborador?"),
    ("P10", "Qual é a política de estacionamento da empresa?"),
]


def tokenize(text):
    t = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode("ascii")
    words = re.findall(r"[a-z0-9]+", t)
    out = []
    for w in words:
        if len(w) <= 2 or w in STOPWORDS:
            continue
        if len(w) > 4 and w.endswith("s"):
            w = w[:-1]
        out.append(w)
    return out


def carregar_corpus_s3():
    obj = s3.get_object(Bucket=BUCKET, Key="raw/metadados.csv")
    meta = list(csv.DictReader(io.StringIO(obj["Body"].read().decode("utf-8"))))
    chunks = []
    for r in meta:
        if r["status"].strip().lower() != "vigente":
            continue  # Regra de vigencia: exclui POL-004 (revogada)
        md = s3.get_object(Bucket=BUCKET, Key=f"raw/{r['arquivo']}")["Body"].read().decode("utf-8")
        parts = re.split(r"^##\s+", md, flags=re.MULTILINE)
        for part in parts[1:]:
            lines = part.strip().splitlines()
            chunks.append({
                "doc_id": r["doc_id"],
                "titulo": r["titulo"],
                "secao": lines[0].strip(),
                "texto": "\n".join(lines[1:]).strip(),
                "status": r["status"],
            })
    return chunks


chunks = carregar_corpus_s3()
doc_tokens = [tokenize(c["secao"]) * 2 + tokenize(c["titulo"]) + tokenize(c["texto"]) for c in chunks]
df = Counter()
for toks in doc_tokens:
    for t in set(toks):
        df[t] += 1
N = len(chunks)
idf = {t: math.log((N + 1) / (f + 1)) + 1.0 for t, f in df.items()}


def tfidf_vec(toks):
    cnt = Counter(toks)
    vec = {t: (c / max(len(toks), 1)) * idf.get(t, 1.0) for t, c in cnt.items()}
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {t: v / norm for t, v in vec.items()}


doc_vecs = [tfidf_vec(t) for t in doc_tokens]


def buscar(pergunta):
    q_vec = tfidf_vec(tokenize(pergunta))
    scored = []
    for c, d_vec in zip(chunks, doc_vecs):
        score = sum(q_vec[t] * d_vec.get(t, 0.0) for t in q_vec)
        if c["doc_id"] == "FAQ-001":
            score *= 0.85
        scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0]


active_model = None


def responder(pergunta, contexto):
    global active_model
    prompt = (
        "Responda de forma objetiva e em texto puro usando APENAS o trecho abaixo. "
        "Nao invente informacoes nem adicione fatos fora do trecho.\n\n"
        f"TRECHO:\n{contexto}\n\n"
        f"PERGUNTA: {pergunta}\nRESPOSTA:"
    )
    candidates = [active_model] if active_model else MODEL_CANDIDATES
    last_err = None
    for mid in candidates:
        try:
            t0 = time.time()
            resp = bedrock.converse(
                modelId=mid,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"maxTokens": 180, "temperature": 0.0},
            )
            ms = int((time.time() - t0) * 1000)
            active_model = mid
            texto = resp["output"]["message"]["content"][0]["text"].strip().replace("\n", " ")
            usage = resp.get("usage", {})
            return texto, ms, usage.get("inputTokens", 0), usage.get("outputTokens", 0), mid
        except ClientError as e:
            last_err = e
    raise last_err


if __name__ == "__main__":
    for pid, pergunta in PERGUNTAS:
        score, ch = buscar(pergunta)
        if score < THRESHOLD:
            print(f"[{pid}] STATUS: nao_encontrado | SCORE: {score:.3f} | FONTE: nenhuma")
        else:
            fonte = f"{ch['doc_id']} - {ch['titulo']} - {ch['secao']}"
            resp_ger, lat_ms, tin, tout, mid = responder(pergunta, ch["texto"])
            print(f"[{pid}] PERGUNTA: {pergunta}")
            print(f"RESPOSTA: {resp_ger}")
            print(f"FONTE: {fonte}")
            print(f"SCORE: {score:.3f}")
            print("STATUS: encontrado")
            print(f"METRICAS: modelo={mid} | latencia_ms={lat_ms} | tokens_in={tin} | tokens_out={tout}\n")
