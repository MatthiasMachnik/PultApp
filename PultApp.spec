# Erstellen mit: pyinstaller PultApp.spec
a = Analysis(
    ["start.py"],
    datas=[("pultapp/resources", "pultapp/resources"), ("pultapp/help", "pultapp/help")],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="PultApp",
    console=False,
    icon="pultapp/resources/mixer.ico",
)
coll = COLLECT(exe, a.binaries, a.datas, name="PultApp")
