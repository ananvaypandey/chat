def build_context(documents) -> str:
    return "\n\n".join(str(document) for document in documents)
