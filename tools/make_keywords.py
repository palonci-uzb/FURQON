"""«Hey Furqon» kalit so'zini sherpa-onnx modeli tushunadigan belgilarga (tokenlarga) aylantiradi.

Ishlatish (kompyuterda, repo ichidan):
    python tools/make_keywords.py

Boshqa papka bo'lsa:
    python tools/make_keywords.py "C:\\yo'l\\kws"

Papkada tokens.txt va bpe.model bo'lishi kerak (model arxividan). Natija: shu papkada keywords.txt.
Eng aniq natija uchun avval:  pip install sentencepiece
Sentencepiece o'rnatilmagan bo'lsa, skript taxminiy (tokens.txt bo'yicha) usulda ishlaydi.
"""
import os
import sys

# Modelga «Hey Furqon» ning turli talaffuzlari beriladi: model so'zni harflar bo'yicha o'qiydi.
PHRASES = [
    "HEY FURQON",
    "HEY FURKON",
    "HEY FURKAN",
    "HEY FOR CON",
]
LABEL = "HEY_FURQON"

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DIR = os.path.normpath(os.path.join(HERE, "..", "android", "app", "src", "main", "assets", "kws"))


def read_vocab(path):
    vocab = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split(" ")
            if parts and parts[0]:
                vocab.add(parts[0])
    return vocab


def greedy(word, vocab):
    """Eng uzun mos tokenni ketma-ket tanlaydi (taxminiy usul)."""
    rest = "\u2581" + word
    out = []
    while rest:
        for end in range(len(rest), 0, -1):
            if rest[:end] in vocab:
                out.append(rest[:end])
                rest = rest[end:]
                break
        else:
            raise ValueError("tokens.txt da '%s' uchun belgi topilmadi" % rest[0])
    return out


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DIR
    tokens_path = os.path.join(folder, "tokens.txt")
    bpe_path = os.path.join(folder, "bpe.model")
    if not os.path.isfile(tokens_path):
        sys.exit("tokens.txt topilmadi: " + tokens_path)
    vocab = read_vocab(tokens_path)

    sp = None
    try:
        import sentencepiece as spm
        if os.path.isfile(bpe_path):
            sp = spm.SentencePieceProcessor()
            sp.load(bpe_path)
        else:
            print("Ogohlantirish: bpe.model topilmadi, taxminiy usul ishlatiladi.")
    except ImportError:
        print("Ogohlantirish: sentencepiece o'rnatilmagan (pip install sentencepiece). Taxminiy usul ishlatiladi.")

    lines = []
    for phrase in PHRASES:
        if sp is not None:
            pieces = sp.encode_as_pieces(phrase)
        else:
            pieces = []
            for w in phrase.split():
                pieces += greedy(w, vocab)
        bad = [p for p in pieces if p not in vocab]
        if bad:
            print("O'tkazib yuborildi (tokens.txt da yo'q: %s): %s" % (" ".join(bad), phrase))
            continue
        lines.append(" ".join(pieces) + " @" + LABEL)
        print("%-12s -> %s" % (phrase, " ".join(pieces)))

    if not lines:
        sys.exit("Birorta ham kalit so'z yasab bo'lmadi.")
    out = os.path.join(folder, "keywords.txt")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("Tayyor:", out)


if __name__ == "__main__":
    main()
