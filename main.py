from pipeline import generate
from render import render


def main() -> None:
    print("请输入你想分析的想法或决策：")
    question = input("> ").strip()
    if not question:
        raise RuntimeError("问题不能为空。")

    contract = generate(question)
    print(render(contract))


if __name__ == "__main__":
    main()
