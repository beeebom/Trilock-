# MajorProject

Three-layer video encryption pipeline:

- Full-frame **AES-256 (CTR)** encryption
- Selective **XOR** reinforcement for detected face regions
- **RSA-2048** digital signatures for per-frame integrity verification

## Run

```bash
python main.py
```

Input video defaults to `rcb.mp4` (see `main.py`).

## Notes

- Large binaries (videos, PDFs, DOCX) and generated artifacts under `outputs/images/` and `outputs/reports/` are ignored by git via `.gitignore`.
- The pipeline writes:
  - `encrypted_video.avi`
  - `decrypted_video.mp4`
  - `combined_original_encrypted.mp4`
  - metrics CSVs under `outputs/csv/`

