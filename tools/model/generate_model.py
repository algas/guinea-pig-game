"""リアル寄りモルモット GLB 生成（実行: python tools/model/generate_model.py）
- 胴体〜頭〜口元を SDF で融合し、マーチングキューブで 1 枚の連続メッシュにする
- 毛色（写真の三毛）は頂点カラー COLOR_0（リニア）
- ボーン 11 本（鼻ボーン追加）、スキンウェイト付き
単位 m / Y-up / 前方 +Z / 原点は足元中央
"""
import json, struct
from pathlib import Path
import numpy as np
import trimesh
from skimage.measure import marching_cubes

rng = np.random.default_rng(3)

# ------------------------------------------------------------ SDF
def sd_ellipsoid(p, c, r):
    q = (p - np.array(c)) / np.array(r)
    k0 = np.linalg.norm(q, axis=-1)
    k1 = np.linalg.norm(q / np.array(r), axis=-1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)

def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)

def smax(a, b, k):
    return -smin(-a, -b, k)

FRONT_LEG = (0.024, 0.074)      # 前足の位置 (x, z)
BACK_LEG = (0.047, -0.050)      # 後ろ足の位置 (x, z)

def body_sdf(p):
    d = sd_ellipsoid(p, (0, 0.068, -0.012), (0.079, 0.068, 0.090))          # 胴
    d = smin(d, sd_ellipsoid(p, (0, 0.071, -0.058), (0.082, 0.070, 0.064)), 0.03)  # 大きなお尻
    d = smin(d, sd_ellipsoid(p, (0, 0.065, 0.028), (0.068, 0.061, 0.066)), 0.03)   # 胸・肩
    d = smin(d, sd_ellipsoid(p, (0, 0.080, 0.080), (0.054, 0.056, 0.058)), 0.035)  # 頭
    for s in (1, -1):                                                           # ふっくらした頬
        d = smin(d, sd_ellipsoid(p, (s * 0.027, 0.060, 0.103), (0.030, 0.029, 0.034)), 0.02)
    d = smin(d, sd_ellipsoid(p, (0, 0.064, 0.124), (0.026, 0.027, 0.028)), 0.015)  # 口元
    for s in (1, -1):                                                           # 前脚（白い毛の短い脚。手首まで）
        d = smin(d, sd_ellipsoid(p, (s * FRONT_LEG[0], 0.026, FRONT_LEG[1] - 0.001), (0.0094, 0.0205, 0.0098)), 0.010)
    d = smax(d, 0.005 - p[..., 1], 0.012)                                         # お腹は床に平たく
    return d

# ------------------------------------------------------------ メッシュ生成
STEP = 0.0026
lo = np.array([-0.10, -0.01, -0.16]); hi = np.array([0.10, 0.16, 0.18])
axes = [np.arange(lo[i], hi[i] + STEP, STEP) for i in range(3)]
G = np.stack(np.meshgrid(*axes, indexing="ij"), -1)
vol = body_sdf(G)
verts, faces, _, _ = marching_cubes(vol, 0.0, spacing=(STEP, STEP, STEP))
verts = verts + lo
body = trimesh.Trimesh(verts, faces[:, ::-1], process=True)   # 外向きの面にする
trimesh.smoothing.filter_taubin(body, lamb=0.5, nu=-0.53, iterations=12)
body = body.simplify_quadric_decimation(face_count=16000)
trimesh.smoothing.filter_taubin(body, lamb=0.5, nu=-0.53, iterations=4)
if body.volume < 0:
    body.invert()

def sdf_normal(p):
    e = 1e-4
    g = np.stack([(body_sdf(p + np.eye(3)[i] * e) - body_sdf(p - np.eye(3)[i] * e)) for i in range(3)], -1)
    return g / np.linalg.norm(g, axis=-1, keepdims=True)

# 表面を探す（レイマーチ）
def surface_hit(origin, direction, t_max=0.3):
    o = np.array(origin, float); dvec = np.array(direction, float); dvec /= np.linalg.norm(dvec)
    t = 0.0
    for _ in range(300):
        d = body_sdf(o + dvec * t)
        if d < 1e-5:
            return o + dvec * t
        t += max(d, 2e-4)
        if t > t_max:
            break
    raise RuntimeError("no hit")

# ------------------------------------------------------------ 小パーツ
def ellipsoid_mesh(radii, center, R=np.eye(3), sub=3):
    m = trimesh.creation.icosphere(subdivisions=sub, radius=1.0)
    n = m.vertices.copy()
    v = n * np.array(radii)
    nn = n / np.array(radii); nn /= np.linalg.norm(nn, axis=1, keepdims=True)
    m.vertices = v @ R.T + np.array(center)
    return m, nn @ R.T

def rot(axis, deg):
    return trimesh.transformations.rotation_matrix(np.radians(deg), axis)[:3, :3]

def petal_ear(side):
    """垂れ耳：付け根は頭に沿って立ち、先端側が外へ丸く折り返す"""
    m = trimesh.creation.icosphere(subdivisions=4, radius=1.0)
    u = m.vertices.copy()
    v = u * np.array([0.0190, 0.0160, 0.0019])            # X=前後の幅, Y=高さ, Z=厚み(外向き)
    yy = np.clip(v[:, 1] + 0.004, 0, None)
    v[:, 2] += 18.0 * yy ** 2                               # 上側ほど外へ折れる
    v[:, 1] -= 4.0 * yy ** 2                                # 折れた分だけ下がる
    v[:, 2] -= 5.0 * v[:, 0] ** 2                           # 前後方向に少しカップ状
    base = surface_hit((side * 0.037, 0.2, 0.052), (0, -1, 0))
    R = rot([0, 0, 1], side * -22) @ rot([0, 1, 0], side * 42)
    center = base + np.array([side * 0.002, 0.0105, -0.001])
    m.vertices = v @ R.T + center
    m.fix_normals()
    return m, m.vertex_normals.copy()

# 目：横から当ててめり込ませる
eyes = []
for s in (1, -1):
    hit = surface_hit((s * 0.12, 0.093, 0.102), (-s, 0, 0))
    n = sdf_normal(hit[None])[0]
    c = hit - n * 0.0035
    eyes.append(ellipsoid_mesh((0.0085, 0.0092, 0.0085), c, sub=3))
nose_hit = surface_hit((0, 0.074, 0.25), (0, 0, -1))
nose = ellipsoid_mesh((0.0062, 0.0042, 0.0026), nose_hit + np.array([0, 0.001, -0.0012]), sub=3)
ears = [petal_ear(1), petal_ear(-1)]

def sd_round_cone(p, a, b, r1, r2):
    """a（半径 r1）から b（半径 r2）へ細くなるカプセル（指に使う）"""
    a = np.asarray(a, float); b = np.asarray(b, float)
    ba = b - a; l2 = ba @ ba; rr = r1 - r2; a2 = l2 - rr * rr; il2 = 1.0 / l2
    pa = p - a; y = pa @ ba; z = y - l2
    x2 = np.sum((pa * l2 - y[..., None] * ba) ** 2, -1)
    y2 = y * y * l2; z2 = z * z * l2; k = np.sign(rr) * rr * rr * x2
    d_mid = (np.sqrt(np.maximum(x2 * a2 * il2, 0)) + y * rr) * il2 - r1
    return np.where(np.sign(z) * a2 * z2 > k, np.sqrt(x2 + z2) * il2 - r2,
                    np.where(np.sign(y) * a2 * y2 < k, np.sqrt(x2 + y2) * il2 - r1, d_mid))

# 足のつくり（足のローカル座標：原点は足の中心の床、つま先が +Z）
#  前足：丸い手のひら＋指 4 本。後ろ足：かかとまで接地する細長い足裏（蹠行）＋指 3 本
PAW = {
    "front": dict(pads=[((0, 0.0042, -0.0012), (0.0058, 0.0042, 0.0060)),       # 手のひら
                        ((0, 0.0100, -0.0028), (0.0044, 0.0070, 0.0046))],      # 手首（毛の中へ）
                  toes=[(-38, 0.0046), (-13, 0.0058), (13, 0.0058), (38, 0.0046)],
                  toe_base=(0, 0.0030, 0.0008), toe_r=(0.0017, 0.0012), lo=(-0.012, 0, -0.012), hi=(0.012, 0.022, 0.014)),
    "back": dict(pads=[((0, 0.0042, -0.0020), (0.0062, 0.0042, 0.0130)),        # 足裏
                       ((0, 0.0058, -0.0118), (0.0055, 0.0058, 0.0060)),        # かかと
                       ((0, 0.0130, -0.0100), (0.0057, 0.0100, 0.0068))],       # 足首（毛の中へ）
                 toes=[(-20, 0.0068), (0, 0.0080), (20, 0.0066)],
                 toe_base=(0, 0.0032, 0.0083), toe_r=(0.0020, 0.0014), lo=(-0.013, 0, -0.022), hi=(0.013, 0.026, 0.024)),
}
FLAT = np.array([1.0, 1.3, 1.0])     # 指は少し平たく

def toe_segments(spec):
    out = []
    b0 = np.array(spec["toe_base"])
    for ang, L in spec["toes"]:
        dvec = np.array([np.sin(np.radians(ang)), 0, np.cos(np.radians(ang))])
        a = b0 + dvec * 0.0030
        tip = a + dvec * L; tip[1] = 0.0016
        out.append((a, tip, dvec))
    return out

def paw_sdf(p, spec):
    d = None
    for c, r in spec["pads"]:
        e = sd_ellipsoid(p, c, r)
        d = e if d is None else smin(d, e, 0.004)
    r1, r2 = spec["toe_r"]
    for a, tip, _ in toe_segments(spec):
        d = smin(d, sd_round_cone(p * FLAT, a * FLAT, tip * FLAT, r1, r2), 0.0011)
    return smax(d, 0.0004 - p[..., 1], 0.0015)   # 足裏は床に平たく

def claw_mesh(L):
    """長さ L の爪（ローカルで +Z 向き、付け根が原点付近）"""
    m = trimesh.creation.icosphere(subdivisions=2, radius=1.0)
    v = m.vertices * np.array([0.00078, 0.00062, L * 0.5])
    t = np.clip(v[:, 2] / (L * 0.5), -1, 1)              # -1:付け根 .. 1:先
    v[:, :2] *= (1 - 0.75 * np.clip(t, 0, 1))[:, None]   # 先細り
    v[:, 2] += L * 0.5
    v[:, 1] -= 0.0006 * ((t + 1) / 2) ** 2               # 先が下へ曲がる
    m.vertices = v
    return m

def paw_mesh(kind, side, at, yaw):
    spec = PAW[kind]; st = 0.0004
    lo_, hi_ = np.array(spec["lo"]), np.array(spec["hi"])
    ax = [np.arange(lo_[i], hi_[i] + st, st) for i in range(3)]
    Gp = np.stack(np.meshgrid(*ax, indexing="ij"), -1)
    v, f, _, _ = marching_cubes(paw_sdf(Gp, spec), 0.0, spacing=(st, st, st))
    m = trimesh.Trimesh(v + lo_, f[:, ::-1], process=True)
    trimesh.smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=6)
    m = m.simplify_quadric_decimation(face_count=1100 if kind == "front" else 1400)
    if m.volume < 0: m.invert()
    q = m.vertices
    e = 1e-5
    nrm = np.stack([paw_sdf(q + np.eye(3)[i] * e, spec) - paw_sdf(q - np.eye(3)[i] * e, spec) for i in range(3)], -1)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    # 色：肉球側（下）と指先はやや濃いピンク、上は明るい
    y = q[:, 1]
    tipz = max(t[1][2] for t in toe_segments(spec))
    col = SKIN + (PAD - SKIN) * (1 - smooth01(y, 0.0006, 0.0026))[:, None] * 0.75
    col = col + (SKIN_LIGHT - col) * smooth01(y, 0.006, 0.014)[:, None]
    col = col + (PAD - col) * 0.35 * smooth01(q[:, 2], tipz - 0.004, tipz)[:, None]
    R = rot([0, 1, 0], side * yaw)
    m.vertices = q @ R.T + np.array([side * at[0], 0, at[1]])
    # 足の甲〜手首は短い毛に覆われているので、その場所の毛色に寄せる（ピンクは指先と足裏だけ）
    toe0 = spec["toe_base"][2]
    if kind == "front":
        furry = smooth01(y, 0.0035, 0.0080) * (1 - smooth01(q[:, 2], toe0 - 0.0005, toe0 + 0.0030))
    else:
        furry = smooth01(y, 0.0070, 0.0130)
    col = col + (coat(m.vertices) * 0.92 - col) * (0.9 * furry)[:, None]
    parts = [(m, nrm @ R.T, col)]
    # 爪：指先から伸びる、先細りで下向きに曲がった小さな角
    for _, tip, dvec in toe_segments(spec):
        cm = claw_mesh(0.0021 if kind == "back" else 0.0017)
        side_v = np.cross([0, 1, 0], dvec)
        basis = np.column_stack([side_v, [0, 1, 0], dvec])
        cm.vertices = cm.vertices @ (rot(side_v, 12) @ basis).T + tip + dvec * 0.0006 + np.array([0, 0.0001, 0])
        cm.vertices = cm.vertices @ R.T + np.array([side * at[0], 0, at[1]])
        cm.fix_normals()
        parts.append((cm, cm.vertex_normals.copy(), CLAW))
    return parts

# ------------------------------------------------------------ 毛色（写真の三毛）
def srgb2lin(c):
    c = np.asarray(c) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

WHITE, ORANGE, BLACK = srgb2lin([240, 236, 228]), srgb2lin([196, 108, 42]), srgb2lin([28, 24, 24])
K = rng.normal(size=(10, 3)); P = rng.uniform(0, 6.28, 10)
def lf_noise(p, f=55):
    return np.sin((p @ K.T) * f + P).mean(-1) * np.sqrt(2)

def smooth01(x, e0, e1):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

def coat(p):
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    n = lf_noise(p)
    zz = z + 0.015 * n + 0.22 * (y - 0.07)
    w = 0.004  # 境界のぼかし幅
    col = np.tile(WHITE, (len(p), 1))
    def paint(mask_soft, c):
        col[:] = col * (1 - mask_soft[:, None]) + c * mask_soft[:, None]
    # 背中のオレンジ（下側は白いお腹に抜ける）
    saddle = smooth01(zz, -0.066, -0.066 + w) * (1 - smooth01(zz, -0.006 - w, -0.006)) \
        * smooth01(y, 0.030 + 0.008 * n, 0.030 + 0.008 * n + w)
    paint(saddle, ORANGE)
    # お尻の黒
    paint(1 - smooth01(zz, -0.092 - w, -0.092 + w), BLACK)
    # 顔：目の周り〜頬はオレンジ、鼻筋と口元は白
    blaze = 0.0075 + np.clip(z - 0.108, 0, None) * 0.9 + 0.0015 * n
    face = smooth01(zz, 0.040, 0.040 + w) * smooth01(np.abs(x), blaze, blaze + 0.0025) \
        * smooth01(y, 0.050 + 0.004 * n, 0.054 + 0.004 * n) * (1 - smooth01(z, 0.128, 0.136))
    paint(face, ORANGE)
    # 左耳側の頭頂の黒ぶち
    cap = smooth01(zz, 0.034, 0.039) * (1 - smooth01(zz, 0.084, 0.090)) \
        * smooth01(y, 0.106 + 0.005 * n, 0.110 + 0.005 * n) * smooth01(x, 0.0 + 0.006 * n, 0.004 + 0.006 * n)
    paint(cap, BLACK)
    return col

SKIN = srgb2lin([214, 150, 138]); SKIN_LIGHT = srgb2lin([226, 176, 164]); PAD = srgb2lin([178, 112, 106])
CLAW = srgb2lin([168, 150, 134]); EAR = srgb2lin([224, 170, 152]); NOSE = srgb2lin([168, 112, 112])
EYE = np.array([0.004, 0.003, 0.003])

feet = {   # 各足のパーツ [(メッシュ, 法線, 色), ...]
    "leg_front.L": paw_mesh("front", 1, FRONT_LEG, 8),
    "leg_front.R": paw_mesh("front", -1, FRONT_LEG, 8),
    "leg_back.L": paw_mesh("back", 1, BACK_LEG, 10),
    "leg_back.R": paw_mesh("back", -1, BACK_LEG, 10),
}

# ------------------------------------------------------------ ボーンとウェイト
nose_c = nose[0].vertices.mean(0)
JOINTS = [
    ("root", -1, (0, 0, 0)),
    ("hips", 0, (0, 0.062, -0.060)),
    ("chest", 1, (0, 0.066, 0.030)),
    ("head", 2, (0, 0.082, 0.068)),
    ("nose", 3, (0, 0.066, 0.116)),
    ("ear.L", 3, tuple(ears[0][0].vertices.mean(0) * [1, 0, 1] + [0, ears[0][0].vertices[:, 1].min() + 0.004, 0])),
    ("ear.R", 3, tuple(ears[1][0].vertices.mean(0) * [1, 0, 1] + [0, ears[1][0].vertices[:, 1].min() + 0.004, 0])),
    ("leg_front.L", 2, (FRONT_LEG[0], 0.022, FRONT_LEG[1])),
    ("leg_front.R", 2, (-FRONT_LEG[0], 0.022, FRONT_LEG[1])),
    ("leg_back.L", 1, (BACK_LEG[0], 0.018, BACK_LEG[1] - 0.008)),
    ("leg_back.R", 1, (-BACK_LEG[0], 0.018, BACK_LEG[1] - 0.008)),
]
JI = {n: i for i, (n, _, _) in enumerate(JOINTS)}
JPOS = np.array([p for _, _, p in JOINTS], float)
LEGS = ["leg_front.L", "leg_front.R", "leg_back.L", "leg_back.R"]

def pack(wdict, n):
    J = np.zeros((n, 4), np.uint16); W = np.zeros((n, 4), np.float32)
    names = list(wdict); M = np.stack([wdict[k] for k in names], 1)
    order = np.argsort(-M, 1)[:, :4]
    for c in range(order.shape[1]):
        W[:, c] = np.take_along_axis(M, order[:, c:c + 1], 1)[:, 0]
        J[:, c] = np.array([JI[k] for k in names])[order[:, c]]
    J[W <= 1e-4] = 0; W[W <= 1e-4] = 0
    W = (W / W.sum(1, keepdims=True)).astype(np.float32)
    W[:, 0] = 1 - W[:, 1:].sum(1)
    return J, W

def body_weights(p):
    z, y = p[:, 2], p[:, 1]
    wh = smooth01(z, 0.030, 0.072)
    wn = smooth01(z, 0.105, 0.130) * smooth01(y, 0.040, 0.050)
    t = smooth01(z, -0.070, 0.030)
    d = {"hips": (1 - t) * (1 - wh), "chest": t * (1 - wh), "head": wh * (1 - wn), "nose": wh * wn}
    legs = {}
    for leg, s in (("leg_front.L", 1), ("leg_front.R", -1)):   # 前脚は脚ボーンにしっかり乗せる
        dxz = np.hypot(p[:, 0] - s * FRONT_LEG[0], p[:, 2] - FRONT_LEG[1])
        legs[leg] = np.exp(-(dxz / 0.013) ** 2) * (1 - smooth01(y, 0.016, 0.042))
    for leg, s in (("leg_back.L", 1), ("leg_back.R", -1)):     # 後ろ足の付け根まわりは少しだけ
        dist = np.linalg.norm(p - np.array([s * BACK_LEG[0], 0.006, BACK_LEG[1]]), axis=1)
        legs[leg] = 0.6 * np.exp(-(dist / 0.02) ** 2) * (1 - smooth01(y, 0.022, 0.036))
    L = np.clip(sum(legs.values()), 0, 0.98)
    d = {k: v * (1 - L) for k, v in d.items()}
    d.update(legs)
    return d

def fixed(n, name):
    return {name: np.ones(n)}

# ------------------------------------------------------------ プリミティブ
def prim(parts):
    P, N, C, J, W, I = [], [], [], [], [], []
    off = 0
    for mesh, normals, color, wd in parts:
        n = len(mesh.vertices)
        P.append(mesh.vertices); N.append(normals)
        C.append(color if color.ndim == 2 else np.tile(color, (n, 1)))
        j, w = pack(wd(mesh.vertices) if callable(wd) else wd, n)
        J.append(j); W.append(w); I.append(mesh.faces + off); off += n
    return [np.concatenate(a) for a in (P, N, C, J, W, I)]

bn = sdf_normal(body.vertices)
fur_prim = prim([(body, bn, coat(body.vertices), body_weights)])
skin_parts = []
for (m, nn), jn in zip(ears, ("ear.L", "ear.R")):
    skin_parts.append((m, nn, EAR, fixed(len(m.vertices), jn)))
skin_parts.append((nose[0], nose[1], NOSE, fixed(len(nose[0].vertices), "nose")))
for jn in LEGS:
    for m, nn, col in feet[jn]:
        skin_parts.append((m, nn, col, fixed(len(m.vertices), jn)))
skin_prim = prim(skin_parts)
eye_prim = prim([(m, nn, EYE, fixed(len(m.vertices), "head")) for m, nn in eyes])

# ------------------------------------------------------------ GLB
class GLB:
    def __init__(s): s.bin = bytearray(); s.views = []; s.acc = []
    def view(s, data, target=None):
        while len(s.bin) % 4: s.bin.append(0)
        v = {"buffer": 0, "byteOffset": len(s.bin), "byteLength": len(data)}
        if target: v["target"] = target
        s.bin += data; s.views.append(v); return len(s.views) - 1
    def add(s, arr, ct, typ, target=None, mm=False, normalized=False):
        a = np.ascontiguousarray(arr); d = {"bufferView": s.view(a.tobytes(), target), "componentType": ct, "count": len(a), "type": typ}
        if normalized: d["normalized"] = True
        if mm: d["min"] = a.min(0).tolist(); d["max"] = a.max(0).tolist()
        s.acc.append(d); return len(s.acc) - 1

# ダウンロードを小さくするため、精度が要らない属性は整数に詰める（glTF の基本仕様の範囲内）
def unorm16(x):
    return np.round(np.clip(x, 0, 1) * 65535).astype(np.uint16)

def weights16(W):
    # 各頂点の合計がちょうど 65535 になるように丸める（端数は最大の要素に寄せる）
    q = np.round(np.clip(W, 0, 1) / W.sum(1, keepdims=True) * 65535).astype(np.int64)
    q[np.arange(len(q)), q.argmax(1)] += 65535 - q.sum(1)
    return q.astype(np.uint16)

def write(path):
    g = GLB(); meshes = []; nodes = []
    for name, (P, N, C, J, W, I), mat in (("fur_body", fur_prim, 0), ("skin_parts", skin_prim, 1), ("eyes", eye_prim, 2)):
        attrs = {"POSITION": g.add(P.astype(np.float32), 5126, "VEC3", 34962, True),
                 "NORMAL": g.add(N.astype(np.float32), 5126, "VEC3", 34962),
                 # 色は 16bit（VEC4 にして 4 バイト境界にそろえる。A は 1）
                 "COLOR_0": g.add(unorm16(np.hstack([C, np.ones((len(C), 1))])), 5123, "VEC4", 34962, normalized=True),
                 "JOINTS_0": g.add(J.astype(np.uint8), 5121, "VEC4", 34962),
                 "WEIGHTS_0": g.add(weights16(W), 5123, "VEC4", 34962, normalized=True)}
        assert I.max() < 65535
        ind = g.add(I.reshape(-1).astype(np.uint16), 5123, "SCALAR", 34963)
        meshes.append({"name": name, "primitives": [{"attributes": attrs, "indices": ind, "material": mat}]})
        nodes.append({"name": name, "mesh": len(meshes) - 1, "skin": 0})
    ibm = []
    for p in JPOS:
        M = np.eye(4); M[:3, 3] = -p; ibm.append(M.flatten(order="F"))
    ibm_acc = g.add(np.array(ibm, np.float32), 5126, "MAT4")
    jn = []
    for name, parent, p in JOINTS:
        local = np.array(p) - (JPOS[parent] if parent >= 0 else 0)
        nodes.append({"name": name, "translation": [float(v) for v in local]}); jn.append(len(nodes) - 1)
    for i, (_, parent, _) in enumerate(JOINTS):
        if parent >= 0: nodes[jn[parent]].setdefault("children", []).append(jn[i])
    gltf = {
        "asset": {"version": "2.0", "generator": "gp_real.py"},
        "scene": 0, "scenes": [{"name": "GuineaPig", "nodes": [0, 1, 2, jn[0]]}],
        "nodes": nodes, "meshes": meshes,
        "skins": [{"name": "guinea_pig_rig", "joints": jn, "inverseBindMatrices": ibm_acc, "skeleton": jn[0]}],
        "materials": [
            {"name": "fur", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.95}},
            {"name": "skin", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.6}},
            {"name": "eye", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 0.08}},
        ],
        "accessors": g.acc, "bufferViews": g.views, "buffers": [{"byteLength": len(g.bin)}],
    }
    js = json.dumps(gltf, separators=(",", ":")).encode(); js += b" " * (-len(js) % 4)
    b = bytes(g.bin) + b"\0" * (-len(g.bin) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(b)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(b), 0x004E4942)); f.write(b)

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    out_glb = root / "public" / "models" / "guinea_pig.glb"
    out_lm = root / "src" / "model" / "landmarks.json"
    write(str(out_glb))
    print("wrote", out_glb.relative_to(root))
    print("body verts/faces:", len(body.vertices), len(body.faces), "watertight:", body.is_watertight)
    json.dump({"eye": eyes[0][0].vertices.mean(0).round(4).tolist(), "nose": nose_c.round(4).tolist()},
              open(out_lm, "w"))
    print("wrote", out_lm.relative_to(root))
    print("joints:", [(n, np.round(p, 3).tolist()) for n, _, p in JOINTS])
