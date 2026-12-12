import unicodedata


def normalizar_texto(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.strip())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return sem_acento.casefold()
