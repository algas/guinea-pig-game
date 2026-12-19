// 部屋の背景（モルモットを飼っている家庭のリビング）。main.js から必要になったときだけ読み込む。
// - 外部の画像は使わず、テクスチャは canvas に描く。乱数はシード固定なので毎回同じ見た目になる
// - 単位 m（実寸）。原点はモルモットの歩き回る範囲の中心（ROAM_RADIUS 0.32m）。その外に小物を置く
// - 初期カメラは (-x, +z) 側から (+x, -z) 方向を見るので、窓・ケージ・ソファはそちら側に置いている
import { TransformNode } from "@babylonjs/core/Meshes/transformNode";
import { StandardMaterial } from "@babylonjs/core/Materials/standardMaterial";
import { DynamicTexture } from "@babylonjs/core/Materials/Textures/dynamicTexture";
import { Texture } from "@babylonjs/core/Materials/Textures/texture";
import { Mesh } from "@babylonjs/core/Meshes/mesh";
import { CreateGround } from "@babylonjs/core/Meshes/Builders/groundBuilder";
import { CreatePlane } from "@babylonjs/core/Meshes/Builders/planeBuilder";
import { CreateBox } from "@babylonjs/core/Meshes/Builders/boxBuilder";
import { CreateCylinder } from "@babylonjs/core/Meshes/Builders/cylinderBuilder";
import { CreateSphere } from "@babylonjs/core/Meshes/Builders/sphereBuilder";
import { CreateDisc } from "@babylonjs/core/Meshes/Builders/discBuilder";
import { CreateTorus } from "@babylonjs/core/Meshes/Builders/torusBuilder";
import { Color3 } from "@babylonjs/core/Maths/math.color";

const HALF = 2.3;        // 部屋の半分の幅（4.6m 四方。カメラが最も離れても壁や家具に入らない大きさ）
const WALL_H = 2.4;
const PEN_R = 0.70;      // サークルの半径

function rng(seed) {     // mulberry32
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function createRoom(scene) {
  const root = new TransformNode("room", scene);
  const meshes = [];
  const add = (m, parent = root) => { m.parent = parent; m.isPickable = false; meshes.push(m); return m; };

  // ---- 材質
  const mat = (name, hex, { spec = 0, emissive = 0.06, tex = null } = {}) => {
    const m = new StandardMaterial("room_" + name, scene);
    m.diffuseColor = Color3.FromHexString(hex);
    m.specularColor = new Color3(spec, spec, spec);
    m.emissiveColor = m.diffuseColor.scale(emissive);
    if (tex) { m.diffuseTexture = tex; m.diffuseColor = Color3.White(); m.emissiveColor = new Color3(emissive, emissive, emissive); }
    return m;
  };
  const canvasTex = (name, w, h, draw, { mip = true, aniso = 4 } = {}) => {
    const t = new DynamicTexture("room_" + name, { width: w, height: h }, scene, mip);
    const c = t.getContext();
    draw(c, w, h);
    t.update(); t.anisotropicFilteringLevel = aniso;
    t.wrapU = t.wrapV = Texture.WRAP_ADDRESSMODE;   // DynamicTexture は初期値が CLAMP（繰り返し貼ると端の色が伸びる）
    return t;
  };

  // フローリング（1 枚で 1.2m 四方。板幅 15cm）
  const floorTex = canvasTex("floor", 1024, 1024, (c, W, H) => {
    const r = rng(11), rows = 8, rh = H / rows;
    for (let i = 0; i < rows; i++) {
      let x = -r() * 400;
      while (x < W) {
        const len = 300 + r() * 400, v = r();
        const R = 190 + v * 30, G = 142 + v * 26, B = 92 + v * 20;
        c.fillStyle = `rgb(${R | 0},${G | 0},${B | 0})`;
        for (const dx of [0, -W, W]) c.fillRect(x + dx, i * rh, len, rh);
        // 木目
        c.save(); c.beginPath(); c.rect(0, i * rh, W, rh); c.clip();
        for (let k = 0; k < 14; k++) {
          const y0 = i * rh + r() * rh, amp = 2 + r() * 5, f = 0.004 + r() * 0.01, ph = r() * 6;
          c.strokeStyle = `rgba(110,70,35,${0.06 + r() * 0.1})`; c.lineWidth = 1 + r() * 1.5;
          c.beginPath();
          for (let px = x; px <= x + len; px += 8) {
            const py = y0 + Math.sin(px * f + ph) * amp;
            px === x ? c.moveTo(px, py) : c.lineTo(px, py);
          }
          c.stroke();
          if (x + len > W) { c.save(); c.translate(-W, 0); c.stroke(); c.restore(); }
        }
        c.restore();
        // 継ぎ目
        c.fillStyle = "rgba(70,45,25,0.55)";
        for (const dx of [0, -W]) c.fillRect(x + len + dx - 1, i * rh, 2, rh);
        x += len;
      }
      c.fillStyle = "rgba(70,45,25,0.6)"; c.fillRect(0, i * rh, W, 2);
    }
  }, { aniso: 8 });
  floorTex.uScale = floorTex.vScale = (HALF * 2) / 1.2;

  // 壁紙（ごく薄い織り目）
  const wallTex = canvasTex("wall", 256, 256, (c, W, H) => {
    const r = rng(5);
    c.fillStyle = "#ece6da"; c.fillRect(0, 0, W, H);
    for (let i = 0; i < 2500; i++) {
      c.fillStyle = r() < 0.5 ? "rgba(255,255,255,0.35)" : "rgba(150,135,110,0.10)";
      c.fillRect(r() * W, r() * H, 1 + r() * 2, 1);
    }
  });
  wallTex.uScale = (HALF * 2) / 0.5; wallTex.vScale = WALL_H / 0.5;

  // ラグ（丸。毛足と縁取り）
  const rugTex = canvasTex("rug", 1024, 1024, (c, W, H) => {
    const r = rng(23), cx = W / 2;
    c.fillStyle = "#e7dcc6"; c.fillRect(0, 0, W, H);
    for (const [rad, col, wid] of [[480, "#b9a37f", 26], [430, "#cdbb98", 8], [180, "#d8c9aa", 6]]) {
      c.strokeStyle = col; c.lineWidth = wid; c.beginPath(); c.arc(cx, cx, rad, 0, Math.PI * 2); c.stroke();
    }
    for (let i = 0; i < 26000; i++) {     // 毛足
      const a = r() * Math.PI * 2, d = Math.sqrt(r()) * 500, x = cx + Math.cos(a) * d, y = cx + Math.sin(a) * d;
      c.strokeStyle = r() < 0.5 ? "rgba(255,250,240,0.35)" : "rgba(120,100,70,0.12)";
      c.lineWidth = 1; c.beginPath(); c.moveTo(x, y); c.lineTo(x + (r() - 0.5) * 6, y + (r() - 0.5) * 6); c.stroke();
    }
  });

  // 牧草（細いわらの筋）
  const hayTex = canvasTex("hay", 256, 256, (c, W, H) => {
    const r = rng(31);
    c.fillStyle = "#a99350"; c.fillRect(0, 0, W, H);
    for (let i = 0; i < 900; i++) {
      const x = r() * W, y = r() * H, a = r() * Math.PI, L = 20 + r() * 60, v = r();
      c.strokeStyle = `rgba(${(200 + v * 40) | 0},${(180 + v * 40) | 0},${(100 + v * 40) | 0},0.8)`;
      c.lineWidth = 1 + r() * 2; c.beginPath(); c.moveTo(x, y); c.lineTo(x + Math.cos(a) * L, y + Math.sin(a) * L); c.stroke();
    }
  });

  // カーテンのひだ
  const curtainTex = canvasTex("curtain", 256, 16, (c, W) => {
    for (let x = 0; x < W; x++) {
      const s = 0.82 + 0.18 * Math.sin((x / W) * Math.PI * 2 * 6);
      c.fillStyle = `rgb(${(238 * s) | 0},${(226 * s) | 0},${(204 * s) | 0})`; c.fillRect(x, 0, 1, 16);
    }
  });

  // 窓の外（空の明るいグラデーション。光源扱いで明るく）
  const skyTex = canvasTex("sky", 64, 256, (c, W, H) => {
    const g = c.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, "#9fc4e8"); g.addColorStop(0.65, "#dcebf5"); g.addColorStop(0.66, "#a9c49a"); g.addColorStop(1, "#8fae84");
    c.fillStyle = g; c.fillRect(0, 0, W, H);
  });

  const M = {
    floor: mat("floor", "#ffffff", { tex: floorTex, spec: 0.08, emissive: 0.05 }),
    wall: mat("wall", "#ffffff", { tex: wallTex, emissive: 0.12 }),
    ceiling: mat("ceiling", "#f4f1ea", { emissive: 0.25 }),
    trim: mat("trim", "#f3efe6", { emissive: 0.15 }),
    rug: mat("rug", "#ffffff", { tex: rugTex, emissive: 0.06 }),
    pen: mat("pen", "#3b3d3f", { spec: 0.3, emissive: 0.1 }),
    cageWire: mat("cageWire", "#ecece8", { spec: 0.3, emissive: 0.1 }),
    tray: mat("tray", "#7fa3b5", { spec: 0.25 }),
    wood: mat("wood", "#b48a5c", { spec: 0.05 }),
    woodDark: mat("woodDark", "#6e4f36", { spec: 0.08 }),
    houseWood: mat("houseWood", "#c9a57a"),
    houseRoof: mat("houseRoof", "#9c7449"),
    houseDoor: mat("houseDoor", "#3a2c22", { emissive: 0 }),
    hay: mat("hay", "#c9b36a"),
    hayPile: mat("hayPile", "#ffffff", { tex: hayTex, emissive: 0.06 }),
    bowl: mat("bowl", "#e9e4dc", { spec: 0.35 }),
    pellet: mat("pellet", "#8f7a4e"),
    carrot: mat("carrot", "#e47a26"),
    leaf: mat("leaf", "#4f8a3c"),
    sofa: mat("sofa", "#8d9a86", { emissive: 0.08 }),
    cushion: mat("cushion", "#d9c6a2", { emissive: 0.08 }),
    curtain: mat("curtain", "#ffffff", { tex: curtainTex, emissive: 0.18 }),
    sky: (() => { const m = mat("sky", "#ffffff", { tex: skyTex }); m.disableLighting = true; m.emissiveTexture = skyTex; return m; })(),
    tv: mat("tv", "#141618", { spec: 0.5, emissive: 0 }),
    pot: mat("pot", "#b4643c"),
    plant: mat("plant", "#3f7a3a"),
    metal: mat("metal", "#c9ccd0", { spec: 0.6 }),
  };

  // ---- 形の作成ヘルパー
  const box = (name, w, h, d, x, y, z, m, ry = 0, parent) => {
    const b = add(CreateBox("room_" + name, { width: w, height: h, depth: d }, scene), parent);
    b.position.set(x, y, z); b.rotation.y = ry; b.material = m; return b;
  };
  const cyl = (name, opts, x, y, z, m, parent) => {
    const c = add(CreateCylinder("room_" + name, { tessellation: 32, ...opts }, scene), parent);
    c.position.set(x, y, z); c.material = m; return c;
  };
  const ball = (name, sx, sy, sz, x, y, z, m, parent) => {
    const s = add(CreateSphere("room_" + name, { segments: 12, diameter: 1 }, scene), parent);
    s.scaling.set(sx, sy, sz); s.position.set(x, y, z); s.material = m; return s;
  };
  const group = (name, x, z, ry = 0) => {
    const g = new TransformNode("room_" + name, scene); g.parent = root; g.position.set(x, 0, z); g.rotation.y = ry; return g;
  };

  // ---- 床・壁・天井
  const floor = add(CreateGround("room_floor", { width: HALF * 2, height: HALF * 2 }, scene));
  floor.material = M.floor;   // 影はラグにだけ落とす（モルモットはラグの上しか歩かない）
  const walls = [[0, -HALF, 0], [HALF, 0, -Math.PI / 2], [0, HALF, Math.PI], [-HALF, 0, Math.PI / 2]];
  for (const [i, [x, z, ry]] of walls.entries()) {
    const w = add(CreatePlane("room_wall" + i, { width: HALF * 2, height: WALL_H, sideOrientation: Mesh.DOUBLESIDE }, scene));
    w.position.set(x, WALL_H / 2, z); w.rotation.y = ry; w.material = M.wall;
    box("baseboard" + i, HALF * 2, 0.07, 0.012, x - Math.sign(x) * 0.006, 0.035, z - Math.sign(z) * 0.006, M.trim, ry);
  }
  const ceil = add(CreatePlane("room_ceiling", { width: HALF * 2, height: HALF * 2, sideOrientation: Mesh.DOUBLESIDE }, scene));
  ceil.position.y = WALL_H; ceil.rotation.x = -Math.PI / 2; ceil.material = M.ceiling;

  // ---- ラグとサークル（モルモットの遊び場）
  const rug = add(CreateDisc("room_rug", { radius: 0.9, tessellation: 72 }, scene));
  rug.rotation.x = Math.PI / 2; rug.position.y = 0.0003; rug.material = M.rug; rug.receiveShadows = true;
  // 細かい部品は 1 つのメッシュにまとめて描画を軽くする。金網も透過テクスチャではなく棒の形状で作る（遠くで棒が消えるため）
  const merge = (name, parts, m, parent) => {
    const merged = Mesh.MergeMeshes(parts, true, true);
    merged.name = "room_" + name; merged.material = m;
    return add(merged, parent);
  };
  {
    const parts = [], n = Math.round((2 * Math.PI * PEN_R) / 0.045);   // 柵の間隔 4.5cm
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2;
      const b = CreateCylinder("bar", { diameter: 0.004, height: 0.3, tessellation: 5 }, scene);
      b.position.set(Math.cos(a) * PEN_R, 0.15, Math.sin(a) * PEN_R); parts.push(b);
    }
    for (const y of [0.012, 0.15, 0.295]) {
      const t = CreateTorus("rail", { diameter: PEN_R * 2, thickness: 0.006, tessellation: 96 }, scene);
      t.position.y = y; parts.push(t);
    }
    merge("pen", parts, M.pen);
  }

  // 木のハウス（入口はモルモット側）
  const house = group("house", 0.33, -0.40, Math.atan2(-0.33, 0.40));
  box("houseL", 0.012, 0.15, 0.20, -0.135, 0.075, 0, M.houseWood, 0, house);
  box("houseR", 0.012, 0.15, 0.20, 0.135, 0.075, 0, M.houseWood, 0, house);
  box("houseB", 0.28, 0.15, 0.012, 0, 0.075, -0.094, M.houseWood, 0, house);
  box("houseF1", 0.075, 0.15, 0.012, -0.1, 0.075, 0.094, M.houseWood, 0, house);
  box("houseF2", 0.075, 0.15, 0.012, 0.1, 0.075, 0.094, M.houseWood, 0, house);
  box("houseF3", 0.13, 0.05, 0.012, 0, 0.125, 0.094, M.houseWood, 0, house);
  box("houseIn", 0.256, 0.148, 0.176, 0, 0.075, 0, M.houseDoor, 0, house);
  const roof = box("houseRoof", 0.31, 0.014, 0.23, 0, 0.158, 0, M.houseRoof, 0, house); roof.rotation.x = -0.12;

  // 牧草の山
  const hay = group("hay", -0.46, -0.22);
  {
    const r = rng(7);
    ball("hayPile", 0.19, 0.11, 0.15, 0, 0.0, 0, M.hayPile, hay);
    ball("hayPile2", 0.12, 0.08, 0.1, 0.05, 0.01, 0.03, M.hayPile, hay);
    const parts = [];
    for (let i = 0; i < 260; i++) {   // 山の表面と、まわりに散らばった牧草
      const a = r() * Math.PI * 2, d = Math.pow(r(), 0.7) * 0.15;
      const top = Math.max(0, 0.05 * (1 - (d / 0.11) ** 2));
      const st = CreateBox("straw", { width: 0.0015, height: 0.0012, depth: 0.03 + r() * 0.06 }, scene);
      st.position.set(Math.cos(a) * d, 0.002 + top * r(), Math.sin(a) * d * 0.8);
      st.rotation.set((r() - 0.5) * 0.7, r() * Math.PI, (r() - 0.5) * 0.3);
      parts.push(st);
    }
    merge("straws", parts, M.hay, hay);
  }

  // えさ皿（ペレット）とにんじん
  const dish = group("dish", 0.48, 0.12);
  cyl("bowl", { diameterTop: 0.11, diameterBottom: 0.09, height: 0.035, cap: Mesh.CAP_START, sideOrientation: Mesh.DOUBLESIDE }, 0, 0.0175, 0, M.bowl, dish);
  cyl("bowlRim", { diameter: 0.11, height: 0.003 }, 0, 0.0005, 0, M.bowl, dish);
  {
    const r = rng(29), parts = [];
    for (let i = 0; i < 70; i++) {   // ペレット（小さな円柱）
      const a = r() * Math.PI * 2, d = Math.sqrt(r()) * 0.04;
      const pe = CreateCylinder("pellet", { diameter: 0.006, height: 0.012, tessellation: 6 }, scene);
      pe.position.set(Math.cos(a) * d, 0.006 + r() * 0.016 * (1 - d / 0.05), Math.sin(a) * d);
      pe.rotation.set(Math.PI / 2 + (r() - 0.5), r() * Math.PI, 0);
      parts.push(pe);
    }
    merge("pellets", parts, M.pellet, dish);
  }
  const carrot = group("carrot", 0.42, 0.26, 0.6);
  const ct = cyl("carrotBody", { diameterTop: 0.024, diameterBottom: 0.002, height: 0.12, tessellation: 16 }, 0, 0.011, 0, M.carrot, carrot);
  ct.rotation.x = Math.PI / 2 - 0.08;
  for (let i = 0; i < 3; i++) {
    const l = ball("carrotLeaf" + i, 0.012, 0.006, 0.06, (i - 1) * 0.008, 0.02, -0.085, M.leaf, carrot);
    l.rotation.y = (i - 1) * 0.35;
  }

  // ---- 窓とカーテン（奥の壁）
  const win = group("window", 0.55, -HALF + 0.001);
  const sky = add(CreatePlane("room_sky", { width: 1.3, height: 1.2, sideOrientation: Mesh.DOUBLESIDE }, scene), win);
  sky.position.set(0, 1.5, 0.002); sky.rotation.y = Math.PI; sky.material = M.sky;
  for (const [w, h, x, y] of [[1.4, 0.06, 0, 2.13], [1.4, 0.08, 0, 0.88], [0.05, 1.3, -0.68, 1.5], [0.05, 1.3, 0.68, 1.5], [0.035, 1.2, 0, 1.5]]) {
    box("winFrame", w, h, 0.05, x, y, 0.025, M.trim, 0, win);
  }
  box("sill", 1.5, 0.025, 0.12, 0, 0.86, 0.06, M.trim, 0, win);
  box("curtainRod", 2.1, 0.02, 0.02, 0, 2.28, 0.12, M.metal, 0, win);
  for (const s of [-1, 1]) box("curtain", 0.38, 2.2, 0.03, s * 0.9, 1.19, 0.1, M.curtain, 0, win);

  // ---- 飼育ケージ（奥の壁ぎわ。ふだんの家）
  const cage = group("cage", -1.15, -HALF + 0.42);
  box("cageTray", 1.2, 0.16, 0.6, 0, 0.08, 0, M.tray, 0, cage);
  box("cageBedding", 1.16, 0.02, 0.56, 0, 0.15, 0, M.hayPile, 0, cage);
  {
    const parts = [], W = 1.2, D = 0.6, H = 0.46, y0 = 0.16, gap = 0.04;
    const edge = (x0, z0, x1, z1) => {   // 1 辺に縦棒を並べる
      const n = Math.round(Math.hypot(x1 - x0, z1 - z0) / gap);
      for (let i = 0; i <= n; i++) {
        const b = CreateCylinder("bar", { diameter: 0.003, height: H, tessellation: 5 }, scene);
        b.position.set(x0 + (x1 - x0) * (i / n), y0 + H / 2, z0 + (z1 - z0) * (i / n)); parts.push(b);
      }
    };
    edge(-W / 2, -D / 2, W / 2, -D / 2); edge(-W / 2, D / 2, W / 2, D / 2);
    edge(-W / 2, -D / 2, -W / 2, D / 2); edge(W / 2, -D / 2, W / 2, D / 2);
    for (const y of [y0 + 0.005, y0 + H]) {          // 上下の枠
      for (const [w, d, z, x] of [[W, 0.006, -D / 2, 0], [W, 0.006, D / 2, 0], [0.006, D, 0, -W / 2], [0.006, D, 0, W / 2]]) {
        const b = CreateBox("rail", { width: w, height: 0.006, depth: d }, scene); b.position.set(x, y, z); parts.push(b);
      }
    }
    for (let x = -W / 2 + gap; x < W / 2; x += gap) {   // 天井の格子
      const b = CreateBox("top", { width: 0.003, height: 0.003, depth: D }, scene); b.position.set(x, y0 + H, 0); parts.push(b);
    }
    merge("cageWire", parts, M.cageWire, cage);
  }
  box("cageHouse", 0.26, 0.16, 0.2, 0.36, 0.24, -0.1, M.houseWood, 0, cage);
  box("cageHouseDoor", 0.1, 0.1, 0.004, 0.36, 0.21, 0.001, M.houseDoor, 0, cage);
  cyl("cageBottle", { diameter: 0.06, height: 0.2 }, -0.4, 0.42, 0.33, M.bowl, cage);
  cyl("cageBottleCap", { diameter: 0.012, height: 0.08 }, -0.4, 0.28, 0.33, M.metal, cage);

  // ---- 観葉植物（ソファの横）
  const plant = group("plant", 2.0, -1.05);
  cyl("pot", { diameterTop: 0.34, diameterBottom: 0.26, height: 0.32 }, 0, 0.16, 0, M.pot, plant);
  {
    const r = rng(3);
    for (let i = 0; i < 16; i++) {
      const a = r() * Math.PI * 2, h = 0.55 + r() * 0.65, d = 0.08 + r() * 0.2;
      const l = ball("plantLeaf" + i, 0.22, 0.03, 0.34, Math.cos(a) * d, h, Math.sin(a) * d, M.plant, plant);
      l.rotation.set(-0.4 - r() * 0.4, -a + Math.PI / 2, 0);
      const st = cyl("plantStem" + i, { diameter: 0.012, height: h, tessellation: 6 }, Math.cos(a) * d * 0.5, h / 2 + 0.15, Math.sin(a) * d * 0.5, M.leaf, plant);
      st.rotation.set(Math.sin(a) * 0.2, 0, -Math.cos(a) * 0.2);
    }
  }

  // ---- ソファ（右の壁ぎわ）
  const sofa = group("sofa", HALF - 0.45, 0.25, -Math.PI / 2);
  box("sofaBase", 1.9, 0.26, 0.86, 0, 0.17, 0, M.sofa, 0, sofa);
  box("sofaSeat", 1.56, 0.14, 0.66, 0, 0.37, 0.07, M.sofa, 0, sofa);
  box("sofaBack", 1.9, 0.5, 0.2, 0, 0.55, -0.33, M.sofa, 0, sofa);
  for (const s of [-1, 1]) box("sofaArm", 0.17, 0.36, 0.86, s * 0.865, 0.48, 0, M.sofa, 0, sofa);
  for (const s of [-1, 1]) box("sofaLeg", 0.05, 0.04, 0.05, s * 0.88, 0.02, 0.36, M.woodDark, 0, sofa);
  const cu = box("cushion", 0.42, 0.4, 0.13, -0.45, 0.6, -0.18, M.cushion, 0.15, sofa); cu.rotation.x = -0.25;

  // ---- 本棚とテレビ台（左の壁ぎわ）
  const shelf = group("shelf", -HALF + 0.17, -0.9, Math.PI / 2);
  box("shelfL", 0.025, 1.8, 0.32, -0.4, 0.9, 0, M.wood, 0, shelf);
  box("shelfR", 0.025, 1.8, 0.32, 0.4, 0.9, 0, M.wood, 0, shelf);
  box("shelfBack", 0.8, 1.8, 0.01, 0, 0.9, -0.155, M.wood, 0, shelf);
  {
    const r = rng(19), cols = ["#a8473a", "#3d5a80", "#e0b44c", "#5b7f5a", "#d9d2c2", "#7a5a8c", "#2f3a3a"];
    for (let k = 0; k < 5; k++) {
      const y = 0.02 + k * 0.44;
      box("shelfBoard" + k, 0.8, 0.025, 0.32, 0, y, 0, M.wood, 0, shelf);
      if (k === 4) break;
      let x = -0.37;
      while (x < 0.3 + r() * 0.05) {
        const w = 0.025 + r() * 0.035, h = 0.2 + r() * 0.12;
        const b = box("book", w, h, 0.2 + r() * 0.06, x + w / 2, y + 0.0125 + h / 2, 0.02, mat("book" + k + "_" + x.toFixed(2), cols[(r() * cols.length) | 0]), 0, shelf);
        if (r() < 0.12) b.rotation.z = 0.15;
        x += w + 0.003;
      }
    }
  }
  const tvb = group("tvBoard", -HALF + 0.22, 0.6, Math.PI / 2);
  box("tvBoard", 1.4, 0.4, 0.4, 0, 0.2, 0, M.woodDark, 0, tvb);
  box("tvStand", 0.3, 0.04, 0.2, 0, 0.42, 0, M.tv, 0, tvb);
  box("tvNeck", 0.06, 0.12, 0.04, 0, 0.48, -0.02, M.tv, 0, tvb);
  box("tvPanel", 1.1, 0.64, 0.04, 0, 0.84, 0, M.tv, 0, tvb);

  // ---- ドア（手前の壁）
  const door = group("door", -0.9, HALF - 0.001, Math.PI);
  box("door", 0.8, 2.0, 0.04, 0, 1.0, 0.02, M.wood, 0, door);
  box("doorFrame", 0.9, 0.05, 0.05, 0, 2.02, 0.02, M.trim, 0, door);
  box("doorKnob", 0.12, 0.025, 0.04, 0.3, 1.0, 0.06, M.metal, 0, door);

  // 動かないので行列と材質を固定して軽くする
  for (const m of meshes) m.freezeWorldMatrix();
  for (const m of new Set(meshes.map((x) => x.material))) m.freeze();
  return root;
}
