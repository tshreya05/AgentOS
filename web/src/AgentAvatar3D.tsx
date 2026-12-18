import { useEffect, useRef } from "react";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

/**
 * The AgentOS agent in 3D: a blocky avatar (block torso, arms and legs, rounded head) with long
 * hair, glowing headphones, a hoodie and an ID badge, standing on a glowing platform.
 * She waves, winks, breathes, and turns towards the pointer. Loaded lazily (three.js is large).
 */

const C = {
  skin: "#f6cfaa",
  cloth: "#211e29",
  clothDark: "#17151d",
  purple: "#8b7cf6",
  hair: "#3b2419",
  hairLight: "#4d3123",
  floor: "#1d1838",
};

function std(color: string, extra: THREE.MeshStandardMaterialParameters = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.78, metalness: 0.02, ...extra });
}

function glow(color = C.purple, intensity = 2.4) {
  return new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: intensity, roughness: 0.4 });
}

function box(w: number, h: number, d: number, r: number, mat: THREE.Material) {
  return new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 4, r), mat);
}

function canvasTexture(w: number, h: number, draw: (g: CanvasRenderingContext2D) => void) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  draw(c.getContext("2d")!);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

/** A smooth wavy lock of hair: a tapering outline with wavy edges, extruded with rounded edges. */
function strand(width: number, length: number, depth: number, amp: number, phase: number) {
  const n = 14;
  const edge = (side: 1 | -1) => Array.from({ length: n + 1 }, (_, i) => {
    const f = i / n;
    const taper = 1 - 0.45 * f * f;
    const wave = amp * Math.sin(f * Math.PI * 2.2 + phase + (side > 0 ? 0.5 : 0));
    return new THREE.Vector2(side * (width / 2) * taper + wave, -length * f);
  });
  const left = edge(-1), right = edge(1).reverse();
  const shape = new THREE.Shape();
  shape.moveTo(left[0].x, left[0].y);
  shape.splineThru(left.slice(1));
  const tip = new THREE.Vector2((left[n].x + right[0].x) / 2, -length - width * 0.25);
  shape.quadraticCurveTo(tip.x, tip.y, right[0].x, right[0].y);
  shape.splineThru(right.slice(1));
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth, bevelEnabled: true, bevelThickness: depth * 0.45, bevelSize: Math.min(width, depth) * 0.3,
    bevelSegments: 5, curveSegments: 20,
  });
  geo.translate(0, 0, -depth / 2);
  geo.computeVertexNormals();
  return geo;
}

function drawFace(g: CanvasRenderingContext2D, wink: boolean) {
  g.clearRect(0, 0, 512, 512);
  const ink = "#1c1216";
  // brows
  g.strokeStyle = "#3b2419";
  g.lineWidth = 12;
  g.lineCap = "round";
  g.beginPath(); g.moveTo(140, 186); g.quadraticCurveTo(175, 166, 208, 182); g.stroke();
  g.beginPath(); g.moveTo(304, 182); g.quadraticCurveTo(337, 166, 372, 186); g.stroke();
  // left eye
  g.fillStyle = ink;
  g.beginPath(); g.ellipse(176, 252, 34, 46, 0, 0, Math.PI * 2); g.fill();
  g.fillStyle = "#fff";
  g.beginPath(); g.arc(189, 232, 13, 0, Math.PI * 2); g.fill();
  // right eye: open or winking
  if (wink) {
    g.strokeStyle = ink;
    g.lineWidth = 13;
    g.beginPath(); g.moveTo(304, 258); g.quadraticCurveTo(337, 226, 370, 258); g.stroke();
  } else {
    g.fillStyle = ink;
    g.beginPath(); g.ellipse(336, 252, 34, 46, 0, 0, Math.PI * 2); g.fill();
    g.fillStyle = "#fff";
    g.beginPath(); g.arc(349, 232, 13, 0, Math.PI * 2); g.fill();
  }
  // blush
  g.fillStyle = "rgba(255, 120, 140, 0.35)";
  g.beginPath(); g.ellipse(128, 322, 36, 19, 0, 0, Math.PI * 2); g.fill();
  g.beginPath(); g.ellipse(384, 322, 36, 19, 0, 0, Math.PI * 2); g.fill();
  // smile
  g.fillStyle = "#5a2328";
  g.beginPath(); g.moveTo(206, 330); g.quadraticCurveTo(256, 418, 306, 330); g.closePath(); g.fill();
  g.fillStyle = "#ff8f9c";
  g.beginPath(); g.moveTo(226, 366); g.quadraticCurveTo(256, 392, 286, 366); g.quadraticCurveTo(256, 352, 226, 366); g.fill();
}

function buildAvatar() {
  const root = new THREE.Group();
  const body = new THREE.Group();
  root.add(body);

  const skin = std(C.skin, { roughness: 0.6 });
  const cloth = std(C.cloth, { roughness: 0.9 });
  const clothDark = std(C.clothDark, { roughness: 0.9 });
  const purple = glow(C.purple, 0.9);
  const hair = std(C.hair, { roughness: 0.7 });
  const hairLight = std(C.hairLight, { roughness: 0.7 });

  // legs and shoes
  for (const x of [-0.5, 0.5]) {
    const leg = box(0.98, 1.85, 1, 0.1, clothDark);
    leg.position.set(x, 1.22, 0);
    const stripe = box(1.0, 0.1, 1.02, 0.03, purple);
    stripe.position.set(x, 0.52, 0);
    const shoe = box(1.02, 0.34, 1.12, 0.12, std("#111016"));
    shoe.position.set(x, 0.17, 0.04);
    const sole = box(1.04, 0.06, 1.14, 0.02, glow("#a99dff", 0.8));
    sole.position.set(x, 0.04, 0.04);
    body.add(leg, stripe, shoe, sole);
  }

  // torso (hoodie)
  const torso = new THREE.Group();
  torso.position.y = 3.1;
  body.add(torso);
  const chest = box(2, 2, 1, 0.14, cloth);
  torso.add(chest);
  const hem = box(2.02, 0.22, 1.02, 0.08, clothDark);
  hem.position.y = -0.9;
  const zip = box(0.05, 1.6, 0.03, 0.01, purple);
  zip.position.set(-0.28, -0.05, 0.51);
  const hood = new THREE.Mesh(new THREE.TorusGeometry(0.52, 0.17, 14, 32), clothDark);
  hood.rotation.x = Math.PI / 2;
  hood.scale.set(1.15, 0.95, 1);
  hood.position.set(0, 0.98, -0.02);
  torso.add(hem, zip, hood);

  // AgentOS mark on the chest
  const logo = new THREE.Mesh(
    new THREE.PlaneGeometry(0.34, 0.34),
    new THREE.MeshStandardMaterial({
      transparent: true, roughness: 0.6, emissive: "#ffffff", emissiveIntensity: 0.25,
      map: canvasTexture(128, 128, (g) => {
        g.fillStyle = "#6d5ef0";
        g.beginPath(); g.roundRect(4, 4, 120, 120, 30); g.fill();
        g.strokeStyle = "#fff"; g.lineWidth = 13; g.lineCap = "round"; g.lineJoin = "round";
        g.beginPath(); g.moveTo(36, 98); g.lineTo(64, 30); g.lineTo(92, 98); g.moveTo(47, 74); g.lineTo(81, 74); g.stroke();
      }),
    }),
  );
  logo.position.set(0.5, 0.45, 0.505);
  torso.add(logo);

  // lanyard and badge
  const lanyardMat = std("#3a3450");
  for (const [x, rz] of [[-0.3, -0.18], [0.12, 0.28]] as const) {
    const strap = box(0.06, 0.7, 0.03, 0.01, lanyardMat);
    strap.position.set(x, 0.55, 0.52);
    strap.rotation.z = rz;
    torso.add(strap);
  }
  const badge = new THREE.Group();
  badge.position.set(-0.1, -0.02, 0.54);
  const badgeBack = box(0.46, 0.6, 0.05, 0.04, std("#2a2735", { roughness: 0.4 }));
  const badgeFace = new THREE.Mesh(
    new THREE.PlaneGeometry(0.42, 0.56),
    new THREE.MeshStandardMaterial({
      transparent: true, roughness: 0.5, emissive: "#ffffff", emissiveIntensity: 0.18,
      map: canvasTexture(168, 224, (g) => {
        g.strokeStyle = "#c2b9ff"; g.lineWidth = 6;
        g.beginPath(); g.roundRect(6, 6, 156, 212, 16); g.stroke();
        g.fillStyle = "#c2b9ff"; g.font = "bold 40px sans-serif"; g.textAlign = "center";
        g.fillText("★", 84, 78);
        g.fillStyle = "#fff"; g.font = "bold 50px sans-serif"; g.fillText("AI", 84, 140);
        g.font = "600 32px sans-serif"; g.fillText("Agent", 84, 184);
      }),
    }),
  );
  badgeFace.position.z = 0.028;
  const clip = box(0.14, 0.08, 0.06, 0.02, std("#9a93b8", { metalness: 0.6, roughness: 0.3 }));
  clip.position.y = 0.32;
  badge.add(badgeBack, badgeFace, clip);
  torso.add(badge);

  // arms: pivot at the shoulder, hanging down
  function arm(side: 1 | -1) {
    const pivot = new THREE.Group();
    pivot.position.set(side * 1.5, 3.95, 0);
    const sleeve = box(0.98, 1.62, 1, 0.12, cloth);
    sleeve.position.y = -0.8;
    const cuff = box(1.0, 0.12, 1.02, 0.03, purple);
    cuff.position.y = -1.45;
    const hand = box(0.94, 0.42, 0.96, 0.16, skin);
    hand.position.y = -1.78;
    pivot.add(sleeve, cuff, hand);
    body.add(pivot);
    return pivot;
  }
  const armLeft = arm(-1);
  const armWave = arm(1);
  armLeft.rotation.z = -0.06;

  // head
  const head = new THREE.Group();
  head.position.y = 4.86;
  head.scale.setScalar(1.22);
  body.add(head);
  const skull = box(1.36, 1.22, 1.2, 0.36, skin);
  head.add(skull);
  const faceCanvas = document.createElement("canvas");
  faceCanvas.width = faceCanvas.height = 512;
  const faceCtx = faceCanvas.getContext("2d")!;
  drawFace(faceCtx, false);
  const faceTex = new THREE.CanvasTexture(faceCanvas);
  faceTex.colorSpace = THREE.SRGBColorSpace;
  faceTex.anisotropy = 4;
  const face = new THREE.Mesh(
    new THREE.PlaneGeometry(1.08, 1.08),
    new THREE.MeshStandardMaterial({ map: faceTex, transparent: true, roughness: 0.6 }),
  );
  face.position.set(0, -0.08, 0.602);
  head.add(face);

  // hair: a full cap, a fringe, a long back panel and wavy locks
  const hairGroup = new THREE.Group();
  head.add(hairGroup);
  const cap = new THREE.Mesh(new THREE.SphereGeometry(0.8, 40, 20, 0, Math.PI * 2, 0, Math.PI * 0.52), hair);
  cap.scale.set(1.0, 0.92, 0.95);
  cap.position.y = 0.17;
  cap.rotation.z = -0.14; // side-swept: the hairline dips on one side
  hairGroup.add(cap);
  const back = new THREE.Mesh(strand(1.75, 2.35, 0.32, 0.06, 0.3), hair);
  back.position.set(0, 0.25, -0.5);
  hairGroup.add(back);
  // locks are parented to the body (not the head), so they fall over the shoulders when she turns
  const locks: THREE.Object3D[] = [];
  for (const side of [-1, 1] as const) {
    const front = new THREE.Mesh(strand(0.5, 2.25, 0.28, 0.07, side > 0 ? 0 : 1.4), hair);
    front.position.set(side * 0.8, 4.78, 0.42);
    front.rotation.set(0.05, side * -0.25, side * 0.04);
    const outer = new THREE.Mesh(strand(0.55, 2.1, 0.34, 0.08, side > 0 ? 0.8 : 2.2), hairLight);
    outer.position.set(side * 0.95, 4.72, -0.32);
    outer.rotation.set(0, side * -1.15, side * 0.06);
    const rear = new THREE.Mesh(strand(0.6, 2.3, 0.3, 0.07, side > 0 ? 1.7 : 0.4), hair);
    rear.position.set(side * 0.72, 5.05, -0.42);
    rear.rotation.set(-0.05, side * 0.3, 0);
    body.add(front, outer, rear);
    locks.push(front, outer, rear);
  }

  // headphones with glowing rings and a mic
  const phones = std("#18161f", { roughness: 0.35, metalness: 0.3 });
  const band = new THREE.Mesh(new THREE.TorusGeometry(0.86, 0.08, 12, 40, Math.PI), phones);
  band.position.y = 0.0;
  band.scale.set(1, 1.08, 1);
  head.add(band);
  const ringMat = glow("#9f92ff", 3);
  for (const side of [-1, 1] as const) {
    const cup = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.26, 28), phones);
    cup.rotation.z = Math.PI / 2;
    cup.position.set(side * 0.86, -0.02, 0.02);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.22, 0.045, 10, 32), ringMat);
    ring.rotation.y = Math.PI / 2;
    ring.position.set(side * 1.0, -0.02, 0.02);
    head.add(cup, ring);
  }
  const micPath = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.9, -0.15, 0.12), new THREE.Vector3(0.82, -0.48, 0.48), new THREE.Vector3(0.36, -0.5, 0.72),
  ]);
  const mic = new THREE.Mesh(new THREE.TubeGeometry(micPath, 20, 0.035, 8), phones);
  const micTip = new THREE.Mesh(new THREE.SphereGeometry(0.075, 16, 12), ringMat);
  micTip.position.copy(micPath.getPoint(1));
  head.add(mic, micTip);

  // platform
  const floor = new THREE.Group();
  const disc = new THREE.Mesh(new THREE.CylinderGeometry(2.5, 2.6, 0.28, 72), std(C.floor, { roughness: 0.35, metalness: 0.4 }));
  disc.position.y = -0.14;
  const floorRing = new THREE.Mesh(new THREE.TorusGeometry(1.95, 0.05, 10, 120), glow("#b4a9ff", 2.6));
  floorRing.rotation.x = Math.PI / 2;
  floorRing.position.y = 0.01;
  const edgeRing = new THREE.Mesh(new THREE.TorusGeometry(2.55, 0.03, 8, 120), glow(C.purple, 1.6));
  edgeRing.rotation.x = Math.PI / 2;
  edgeRing.position.y = -0.02;
  floor.add(disc, floorRing, edgeRing);
  root.add(floor);

  return {
    root, body, torso, head, armWave, armLeft, locks, hairGroup, badge,
    rings: [ringMat, floorRing.material as THREE.MeshStandardMaterial],
    setWink(w: boolean) { drawFace(faceCtx, w); faceTex.needsUpdate = true; },
  };
}

export default function AgentAvatar3D({ wave, still }: { wave: number; still: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  const waveAt = useRef(0);

  // A new `wave` value starts an extra-big wave.
  useEffect(() => { waveAt.current = performance.now(); }, [wave]);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "low-power" });
    } catch {
      return; // no WebGL: the speech bubble and buttons still work
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(24, 1, 0.1, 100);
    camera.position.set(0, 4.0, 20.5);
    camera.lookAt(0, 3.0, 0);

    scene.add(new THREE.HemisphereLight("#d6d0ff", "#2a2440", 1.5));
    const key = new THREE.DirectionalLight("#ffffff", 2.4);
    key.position.set(4, 7, 8);
    const rim = new THREE.DirectionalLight("#8b7cf6", 4);
    rim.position.set(-5, 5, -5);
    const fill = new THREE.DirectionalLight("#2dd4bf", 1.1);
    fill.position.set(6, 2, -3);
    const under = new THREE.PointLight("#8b7cf6", 6, 6);
    under.position.set(0, 0.4, 1.5);
    scene.add(key, rim, fill, under);

    const a = buildAvatar();
    const lockBase = a.locks.map((l) => l.rotation.z);
    a.root.rotation.y = 0.32;
    scene.add(a.root);

    const size = () => {
      const w = el.clientWidth, h = el.clientHeight;
      if (!w || !h) return;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    size();
    const ro = new ResizeObserver(size);
    ro.observe(el);

    const pointer = { x: 0, y: 0 };
    const onMove = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      pointer.x = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width / 2)) / (window.innerWidth / 2)));
      pointer.y = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height * 0.3)) / (window.innerHeight / 2)));
    };

    const pose = (t: number) => {
      const since = (performance.now() - waveAt.current) / 1000;
      const burst = since < 1.6 && waveAt.current > 0;
      const cycle = t % 5;
      const waving = burst || cycle < 1.8;
      const amp = burst ? 0.42 : waving ? 0.3 : 0.05;
      const speed = burst ? 9 : 6.5;
      a.armWave.rotation.z = 2.45 + Math.sin(t * speed) * amp;
      a.armWave.rotation.x = -0.25;
      a.armLeft.rotation.x = Math.sin(t * 1.7) * 0.05;
      a.body.position.y = Math.sin(t * 1.8) * 0.05;
      a.torso.scale.set(1, 1 + Math.sin(t * 1.8) * 0.012, 1);
      a.badge.rotation.z = Math.sin(t * 1.8 + 0.6) * 0.06;
      for (const [i, lock] of a.locks.entries()) lock.rotation.z = lockBase[i] + Math.sin(t * 1.5 + i) * 0.03;
      a.head.rotation.y += (pointer.x * 0.45 - a.head.rotation.y) * 0.08;
      a.head.rotation.x += (pointer.y * 0.18 - a.head.rotation.x) * 0.08;
      a.head.rotation.z = Math.sin(t * 0.9) * 0.04;
      a.root.rotation.y += (0.32 + pointer.x * 0.18 - a.root.rotation.y) * 0.05;
      const pulse = 2.2 + Math.sin(t * 2.6) * 0.9;
      for (const m of a.rings) m.emissiveIntensity = pulse;
      const wink = t % 4.6 > 3.0 && t % 4.6 < 3.4;
      if (wink !== winking) { winking = wink; a.setWink(wink); }
    };

    let winking = false;
    let frame = 0;
    let visible = true;
    const start = performance.now();
    const loop = () => {
      frame = requestAnimationFrame(loop);
      if (!visible || document.hidden) return;
      pose((performance.now() - start) / 1000);
      renderer.render(scene, camera);
    };

    let io: IntersectionObserver | undefined;
    if (still) {
      a.armWave.rotation.set(-0.25, 0, 2.45);
      a.setWink(true);
      renderer.render(scene, camera);
      ro.disconnect();
      const again = new ResizeObserver(() => { size(); renderer.render(scene, camera); });
      again.observe(el);
      return () => { again.disconnect(); cleanup(); };
    }
    window.addEventListener("pointermove", onMove, { passive: true });
    io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(el);
    loop();

    function cleanup() {
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", onMove);
      io?.disconnect();
      ro.disconnect();
      scene.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose();
        const mats = Array.isArray(m.material) ? m.material : m.material ? [m.material] : [];
        for (const mat of mats) {
          (mat as THREE.MeshStandardMaterial).map?.dispose();
          mat.dispose();
        }
      });
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    }
    return cleanup;
  }, [still]);

  return <div ref={host} className="agent-3d" />;
}
