import argparse
import json
import runpy
import subprocess
import sys
from pathlib import Path


def export_annotations(manifest, destination):
    from prices_analyzer.server import prompts
    from prices_analyzer.server.schemas import Recognition

    examples = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        expected = Recognition.model_validate(record["expected"])
        image = (manifest.parent / record["image"]).resolve(strict=True)
        prompt = prompts.DETAIL if record["detail"] else prompts.CATALOG
        examples.append(
            {
                "image": str(image),
                "conversations": [
                    {
                        "from": "human",
                        "value": "<image>\n"
                        + prompt
                        + "\nExtract the visible product information.",
                    },
                    {"from": "gpt", "value": expected.model_dump_json()},
                ],
            }
        )
    if not examples:
        raise ValueError(f"No training annotations in {manifest}")
    destination.write_text(
        json.dumps(examples, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def train(args):
    try:
        import torch
    except ImportError as error:
        raise SystemExit(
            "Install CUDA-enabled PyTorch in the training environment."
        ) from error

    if (
        not torch.cuda.is_available()
        or not torch.version.cuda
        or not torch.cuda.is_bf16_supported()
    ):
        raise SystemExit(
            "Training requires a CUDA-enabled PyTorch build and a GPU with BF16 support."
        )
    free, total = torch.cuda.mem_get_info()
    print(
        f"{torch.cuda.get_device_name()} | PyTorch {torch.__version__} | CUDA {torch.version.cuda}"
    )
    print(f"VRAM free {free / 2**30:.1f} GiB of {total / 2**30:.1f} GiB")
    if free < args.min_free_gib * 2**30:
        raise SystemExit("Free GPU memory is below the configured preflight threshold.")
    repo = args.qwen_checkout.resolve(strict=True) / "qwen-vl-finetune"
    if not (repo / "qwenvl/train/train_qwen.py").is_file():
        raise SystemExit("Provide a checkout of the official Qwen3-VL repository.")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if (output / "adapter").exists():
        raise SystemExit("Choose an output directory without a previous adapter run.")
    annotation = output / "train.json"
    export_annotations(args.manifest, annotation)
    # The upstream trainer queries the distributed rank even on a single GPU.
    subprocess.run(
        [
            sys.executable,
            "-m",
            "torch.distributed.run",
            "--standalone",
            "--nproc-per-node=1",
            "--run-path",
            str(Path(__file__).resolve()),
            "--qwen-worker",
            str(annotation),
            "--model_name_or_path",
            args.base,
            "--dataset_use",
            "prices_catalog",
            "--output_dir",
            str(output / "adapter"),
            "--lora_enable",
            "True",
            "--lora_r",
            "8",
            "--lora_alpha",
            "16",
            "--bf16",
            "True",
            "--tune_mm_vision",
            "False",
            "--tune_mm_mlp",
            "False",
            "--per_device_train_batch_size",
            "1",
            "--gradient_accumulation_steps",
            "8",
            "--gradient_checkpointing",
            "True",
            "--learning_rate",
            "2e-5",
            "--model_max_length",
            "4096",
            "--max_pixels",
            "1152000",
            "--num_train_epochs",
            str(args.epochs),
            "--dataloader_num_workers",
            "0",
            "--save_strategy",
            "epoch",
            "--report_to",
            "none",
        ],
        cwd=repo,
        check=True,
    )


def run_qwen_worker():
    sys.argv.pop(1)
    annotation = sys.argv.pop(1)
    sys.path.insert(0, str(Path.cwd()))
    from qwenvl.data import data_dict

    data_dict["prices_catalog"] = {"annotation_path": annotation, "data_path": ""}
    runpy.run_module("qwenvl.train.train_qwen", run_name="__main__")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--qwen-worker"]:
        run_qwen_worker()
        sys.exit(0)
    parser = argparse.ArgumentParser()
    parser.add_argument("qwen_checkout", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--base", default="Qwen/Qwen3-VL-2B-Instruct")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--min-free-gib", type=float, default=10)
    args = parser.parse_args()
    if args.epochs < 1 or args.min_free_gib <= 0:
        parser.error("Training requires positive epochs and minimum free GPU memory")
    if args.manifest.parent.name != "train":
        parser.error("Pass only the train split manifest")
    train(args)
