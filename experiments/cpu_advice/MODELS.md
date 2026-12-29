# Local model files and replay

The inference files are not included in this repository. Use a separate Python 3.12 environment with the versions in [requirements.txt](requirements.txt). The measured run used Python 3.12.16 on Linux. Check each file against its SHA-256 digest before loading it.

| Key | GGUF checkpoint at tested revision | SHA-256 |
|---|---|---|
| qwen | [Qwen2.5 0.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf) | `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db` |
| q15 | [Qwen2.5 1.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/blob/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf) | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |
| smol | [SmolLM2 1.7B Instruct Q4_K_M](https://huggingface.co/HuggingFaceTB/SmolLM2-1.7B-Instruct-GGUF/blob/2d4a76a30b4af41ecd395c35725ac11688d4cfe4/smollm2-1.7b-instruct-q4_k_m.gguf) | `decd2598bc2c8ed08c19adc3c8fdd461ee19ed5708679d1c54ef54a5a30d4f33` |

From this directory, recompute the published counts without any model, network calls or third-party packages.

```bash
python review.py report
```

To collect a new run, use a **fresh private directory**. The following commands assume you have set MODEL_DIR to a folder containing the three verified files renamed to their respective keys. Do not commit the local replies, review key or model weights.

```bash
out=$(mktemp -d)
for name in qwen q15 smol; do
  python compare.py "$MODEL_DIR/$name.gguf" "$out/$name.jsonl" || exit 1
done
python review.py prepare "$out"
```

The recorded run generated the inputs once before inference. The replay entry point generates the same fixtures before each model. Review preparation verifies that all inputs match across models. A different operating system, math library path or pytest format can change hashes relative to the published run. Keep the environment constant within a comparison.

Give the reviewer only the shuffled blind.jsonl file and case-specific reference criteria from cases.py. Save two binary digits per response, cause first and check second, in marks.txt in that directory. Use 00 for missing advice. Keep the key private until marks are fixed. Each new shuffle produces new row numbers.

```bash
python review.py ledger "$out"
python review.py report "$out"
```
