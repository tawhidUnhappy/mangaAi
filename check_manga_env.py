import sys, traceback
try:
    import torch
    print("torch:", torch.__version__)
    print("cuda available:", torch.cuda.is_available())
    if torch.cuda.is_available():
        try:
            print("device name:", torch.cuda.get_device_name(0))
        except Exception as e:
            print("device name query failed:", e)
except Exception:
    print("torch import or cuda check failed")
    traceback.print_exc()

# check coqui-tts import
try:
    from TTS.api import TTS
    print("Coqui TTS 'TTS.api' import OK (via TTS API).")
except Exception:
    try:
        import coqui_tts
        print("coqui_tts import OK.")
    except Exception:
        print("Coqui TTS import failed; see traceback:")
        traceback.print_exc()
        sys.exit(2)

print("Environment checks done.")
