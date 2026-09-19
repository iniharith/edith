"""CLI for training EDITH's custom tokenizer."""
import argparse
from tokenizer.train import train_tokenizer

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+")
    parser.add_argument("--output", default="outputs/edith-tokenizer.json")
    parser.add_argument("--vocab-size", type=int, default=32000)
    args = parser.parse_args()
    print(train_tokenizer(args.files, args.output, args.vocab_size))

if __name__ == "__main__": main()
