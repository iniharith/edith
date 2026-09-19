import argparse
from training.token_shards import build_shards

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", required=True)
    parser.add_argument("--tokenizer", required=True)
    parser.add_argument("--output", default="outputs/shards")
    parser.add_argument("--validation-fraction", type=float, default=0.01)
    args = parser.parse_args()
    print(build_shards(args.corpus, args.tokenizer, args.output, args.validation_fraction))

if __name__ == "__main__": main()
