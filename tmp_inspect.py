from pathlib import Path
root = Path(r'C:/Users/parde/OneDrive/Desktop/Composio')
for rel in ['agent/refine.py','agent/research.py','agent/verify.py','test_refine_safety.py']:
    p = root / rel
    print(f'--- {rel} ---', p.exists(), p.stat().st_size if p.exists() else None)
