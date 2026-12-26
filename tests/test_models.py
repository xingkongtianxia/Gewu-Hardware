"""按 README 的工况复算，并在装有 ngspice 时运行所有教学网表。"""

import math
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "公开版" / "models"
NGSPICE = os.environ.get("NGSPICE") or shutil.which("ngspice_con") or shutil.which("ngspice")
DEFAULT = ".param RP=10k CB=100p"
# ngspice 47 参考值，时间用秒，电压用伏，电流用安。简单 RC 和直流值直接由电路计算。
EXPECTED = {
    "bemf-step": {"big": 6.30134e-5, "small": 6.30132e-7},
    "bjt-ce": {"vc10": 3.0, "vc15": 2.0, "vc30": 0.156782, "vb30": 0.678115},
    "diode-clip": {"pin2": 2.0, "pin5": 3.89807, "injected": 1.10193e-3},
    "gate-rc": {"fast": math.log(9) * 10 * 2e-9, "slow": math.log(9) * 30 * 2e-9},
    "i2c-rise": {"tr3070": math.log(7 / 3) * 10000 * 100e-12},
    "op-feedback": {"vo": 1.99990, "err": 1.99990e-5, "ramp1": -0.999985, "ramp2": -1.99996},
    "pdn-step": {"vbefore": 3.3 - 0.1 * 0.08, "vmin": 3.250, "vlate": 3.3 - 0.6 * 0.08},
    "source-series": {"vpeak": 4.97721, "vfirst": 4.71293, "vsecond": 2.69824, "t70": 2.21198e-9},
}


def netlist(name):
    text = (MODELS / (name + ".cir")).read_text(encoding="utf-8")
    directives = set(re.findall(r"^\s*\.(\S+)", text.lower(), re.M))
    unexpected = directives - {"param", "temp", "model", "tran", "meas", "end"}
    if unexpected or not text.rstrip().lower().endswith(".end"):
        raise ValueError(f"{name} 需要完整独立的瞬态网表，请检查 .end 和指令 {unexpected}")
    return text


class Examples(unittest.TestCase):
    def test_standalone_models(self):
        self.assertEqual({p.stem for p in MODELS.glob("*.cir")}, set(EXPECTED))
        for name, readings in EXPECTED.items():
            measures = re.findall(r"^\.meas\s+tran\s+(\w+)", netlist(name), re.M | re.I)
            self.assertCountEqual(measures, readings.keys(), name)

    def test_i2c_table(self):
        self.assertEqual(netlist("i2c-rise").count(DEFAULT), 1)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        rows = re.findall(r"`RP=([\d.]+)k CB=(\d+)p` \| ([\d.]+) ns \| (超出|剩余) ([\d.]+) ns", readme)
        self.assertCountEqual([(row[0], row[1]) for row in rows], [("10", "100"), ("10", "30"), ("2.2", "100")])
        for resistance, capacitance, rise, verdict, margin in rows:
            ns = math.log(7 / 3) * float(resistance) * float(capacitance)
            self.assertAlmostEqual(ns, float(rise), delta=0.05)
            self.assertAlmostEqual(abs(300 - ns), float(margin), delta=0.05)
            self.assertEqual(verdict, "超出" if ns > 300 else "剩余")


@unittest.skipUnless(NGSPICE, "找不到 ngspice，可设置 NGSPICE 指向控制台程序")
class Simulation(unittest.TestCase):
    def simulate(self, text, expected):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "example.cir"
            path.write_text(text, encoding="utf-8")
            # 教学网表只用内置模型。隔离系统 spinit 和用户 .spiceinit，避免依赖本机扩展库。
            (path.parent / "spinit").write_text("* Built-in models only\n", encoding="ascii")
            run = subprocess.run(
                [NGSPICE, "-n", "-b", path.name], cwd=folder, timeout=30,
                env={**os.environ, "SPICE_SCRIPTS": folder},
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding="utf-8", errors="replace",
            )
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertNotRegex(run.stdout, r"(?i)\b(error|failed|fatal|warning)\b")
        for key, value in expected.items():
            results = re.findall(rf"^\s*{key}\s*=\s*(\S+)", run.stdout, re.M | re.I)
            self.assertEqual(len(results), 1, f"{key}\n{run.stdout}")
            # 电源时域算例需分辨 2 mV 的差别，其余读数允许 0.5% 的相对偏差。
            tolerance = 0.0005 if key in {"vbefore", "vmin", "vlate"} else abs(value) * 0.005
            self.assertAlmostEqual(float(results[0]), value, delta=tolerance, msg=key)

    def test_default_models(self):
        for name, expected in EXPECTED.items():
            with self.subTest(model=name):
                self.simulate(netlist(name), expected)

    def test_i2c_variants(self):
        source = netlist("i2c-rise")
        for params, rise_ns in [("RP=10k CB=30p", 254.2), ("RP=2.2k CB=100p", 186.4)]:
            with self.subTest(params=params):
                self.simulate(source.replace(DEFAULT, ".param " + params), {"tr3070": rise_ns * 1e-9})
