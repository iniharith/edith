"""Train EDITH's own BPE tokenizer from approved local corpus files."""
from pathlib import Path
from tokenizers import Tokenizer
from tokenizers.models import BPE
from tokenizers.pre_tokenizers import ByteLevel
from tokenizers.decoders import ByteLevel as ByteLevelDecoder
from tokenizers.trainers import BpeTrainer

SPECIAL_TOKENS = ["<unk>", "<bos>", "<eos>", "<pad>", "<tool>", "</tool>"]

def train_tokenizer(files: list[str | Path], output: str | Path, vocab_size: int = 32000) -> Path:
    paths = [str(Path(path).resolve()) for path in files]
    if not paths or any(not Path(path).is_file() for path in paths):
        raise ValueError("tokenizer training requires existing approved corpus files")
    if vocab_size < len(SPECIAL_TOKENS) + 16:
        raise ValueError("vocabulary size is too small")
    tokenizer = Tokenizer(BPE(unk_token="<unk>"))
    tokenizer.pre_tokenizer = ByteLevel(add_prefix_space=False)
    tokenizer.decoder = ByteLevelDecoder()
    trainer = BpeTrainer(vocab_size=vocab_size, special_tokens=SPECIAL_TOKENS, show_progress=False)
    tokenizer.train(paths, trainer)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    tokenizer.save(str(target))
    return target
