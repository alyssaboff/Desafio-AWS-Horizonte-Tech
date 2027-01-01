import json
import urllib.parse
from datetime import datetime, timezone
import boto3
from botocore.exceptions import ClientError

s3 = boto3.client("s3")
MANIFEST_PREFIX = "trusted/ingestao_manifesto/"


def lambda_handler(event, context):
    # Modo opcional para o teste de acesso negado (Parte 0)
    if event.get("teste_acesso_negado"):
        try:
            s3.list_buckets()
            return {"status": "INESPERADO_PERMITIDO"}
        except ClientError as e:
            msg = {
                "teste": "s3:ListAllMyBuckets",
                "resultado": "ACESSO_NEGADO",
                "erro": e.response["Error"]["Code"],
                "mensagem": e.response["Error"]["Message"],
            }
            print(json.dumps(msg, ensure_ascii=False))
            return msg

    resultados = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        if key.endswith("/"):
            continue

        head = s3.head_object(Bucket=bucket, Key=key)
        tamanho = head["ContentLength"]
        etag = head["ETag"].strip('"')
        modificado_em = head["LastModified"].astimezone(timezone.utc).isoformat()
        recebido_em = datetime.now(timezone.utc).isoformat()

        nome_arquivo = key.split("/")[-1]
        manifest_key = f"{MANIFEST_PREFIX}{nome_arquivo}.json"

        # Idempotencia: se o mesmo arquivo (ETag + tamanho) ja foi processado, nao duplica
        try:
            resp = s3.get_object(Bucket=bucket, Key=manifest_key)
            manifesto_anterior = json.loads(resp["Body"].read().decode("utf-8"))
            if (
                manifesto_anterior.get("etag") == etag
                and manifesto_anterior.get("tamanho_bytes") == tamanho
            ):
                log_entry = {
                    "status": "IGNORADO_DUPLICADO",
                    "bucket": bucket,
                    "arquivo": key,
                    "tamanho_bytes": tamanho,
                    "etag": etag,
                    "primeira_ingestao_em": manifesto_anterior.get("recebido_em"),
                    "tentativa_reenvio_em": recebido_em,
                }
                print(json.dumps(log_entry, ensure_ascii=False))
                resultados.append(log_entry)
                continue
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("NoSuchKey", "404"):
                raise

        registro = {
            "status": "PROCESSADO",
            "bucket": bucket,
            "arquivo": key,
            "tamanho_bytes": tamanho,
            "etag": etag,
            "modificado_em": modificado_em,
            "recebido_em": recebido_em,
        }
        s3.put_object(
            Bucket=bucket,
            Key=manifest_key,
            Body=json.dumps(registro, ensure_ascii=False, indent=2).encode("utf-8"),
            ContentType="application/json",
        )
        print(json.dumps(registro, ensure_ascii=False))
        resultados.append(registro)

    return {"statusCode": 200, "processados": resultados}
