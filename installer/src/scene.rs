//! The evening behind everything: sky, sun, clouds, mountains and water, all slowly moving.
use crate::look::decode;
use eframe::egui::{self, Color32, Mesh, Painter, Pos2, Rect, Shape, Stroke, TextureHandle, TextureOptions, pos2, vec2};
use std::sync::OnceLock;

pub struct Art {
    pub logo: TextureHandle,
    pub sun: TextureHandle,
    pub glow: TextureHandle,
    pub gradient: TextureHandle,
    pub cases: [TextureHandle; 3],
    pub pages: [TextureHandle; 6],
    clouds: TextureHandle,
    far: TextureHandle,
    near: TextureHandle,
}

static ART: OnceLock<Art> = OnceLock::new();

pub fn art() -> &'static Art {
    ART.get().expect("load comes first")
}

pub fn load(ctx: &egui::Context) {
    let get = |n: &str, d: &[u8], o: TextureOptions| ctx.load_texture(n, decode(d).expect("made by art.py"), o);
    macro_rules! t {
        ($n:literal) => {
            get($n, include_bytes!(concat!("../assets/", $n, ".png")), TextureOptions::LINEAR)
        };
        ($n:literal, again) => {
            get($n, include_bytes!(concat!("../assets/", $n, ".png")), TextureOptions::LINEAR_REPEAT)
        };
    }
    let _ = ART.set(Art {
        logo: t!("logo"),
        sun: t!("sun"),
        glow: t!("glow"),
        gradient: t!("gradient"),
        cases: [t!("case0"), t!("case1"), t!("case2")],
        pages: [t!("page-need"), t!("page-drives"), t!("page-install"), t!("page-games"), t!("page-mod"), t!("page-types")],
        clouds: t!("clouds", again),
        far: t!("far"),
        near: t!("near"),
    });
}

const WHOLE: Rect = Rect { min: pos2(0.0, 0.0), max: pos2(1.0, 1.0) };
/// where the water begins
const HORIZON: f32 = 0.8;

/// Light that is added to what is behind it.
pub fn light(c: Color32, k: f32) -> Color32 {
    let f = |v: u8| (v as f32 * k.clamp(0.0, 1.0)) as u8;
    Color32::from_rgba_premultiplied(f(c.r()), f(c.g()), f(c.b()), 0)
}

fn bands(p: &Painter, r: Rect, stops: &[(f32, [u8; 3])]) {
    let mut m = Mesh::default();
    for (i, (at, c)) in stops.iter().enumerate() {
        let (y, c) = (r.top() + r.height() * at, Color32::from_rgb(c[0], c[1], c[2]));
        m.colored_vertex(pos2(r.left(), y), c);
        m.colored_vertex(pos2(r.right(), y), c);
        if i > 0 {
            let n = i as u32 * 2;
            m.add_triangle(n - 2, n - 1, n);
            m.add_triangle(n - 1, n, n + 1);
        }
    }
    p.add(Shape::mesh(m));
}

/// Always the same number between 0 and 1 for the same n.
fn chance(n: u32) -> f32 {
    let mut x = n.wrapping_mul(0x9E37_79B9) ^ 0x5bd1_e995;
    x = (x ^ (x >> 15)).wrapping_mul(0x85eb_ca6b);
    x = (x ^ (x >> 13)).wrapping_mul(0xc2b2_ae35);
    ((x ^ (x >> 16)) & 0xffff) as f32 / 65536.0
}

/// `sun`: its middle, in parts of the window. `lean`: -1 to 1, where the mouse is.
pub fn draw(p: &Painter, r: Rect, t: f32, sun: Pos2, lean: f32) {
    let at = |x: f32, y: f32| pos2(r.left() + r.width() * x, r.top() + r.height() * y);
    let low = ((sun.y - 0.25) / 0.55).clamp(0.0, 1.0); // how far the evening is
    let sky = Rect::from_min_max(r.min, at(1.0, HORIZON));
    let mix = |a: [u8; 3], b: [u8; 3]| std::array::from_fn(|i| (a[i] as f32 * (1.0 - low) + b[i] as f32 * low) as u8);
    bands(
        p,
        sky,
        &[
            (0.0, mix([20, 11, 46], [13, 7, 33])),
            (0.32, mix([52, 24, 88], [36, 16, 70])),
            (0.62, mix([126, 44, 112], [96, 32, 98])),
            (0.84, mix([214, 78, 102], [188, 60, 104])),
            (1.0, mix([255, 152, 104], [255, 124, 96])),
        ],
    );
    for i in 0..110 {
        let (x, y) = (chance(i * 3), chance(i * 3 + 1).powf(1.4) * 0.55);
        let k = (0.35 + 0.65 * (t * (0.5 + chance(i * 3 + 2)) + i as f32).sin().abs()) * (1.0 - y / 0.6);
        p.circle_filled(at(x, y) - vec2(lean * 2.0, 0.0), 0.6 + chance(i * 7) * 0.9, light(Color32::from_rgb(255, 236, 226), k * 0.9));
    }
    // now and then a shooting star
    let (turn, s) = ((t / 17.0) as u32, t % 17.0 - 9.0);
    if (0.0..0.9).contains(&s) {
        let from = at(0.25 + chance(turn) * 0.6, 0.04 + chance(turn + 9) * 0.16);
        let k = (s / 0.9 * std::f32::consts::PI).sin();
        for i in 0..14 {
            let q = (s * 420.0 - i as f32 * 6.0).max(0.0);
            p.circle_filled(from + vec2(-q, q * 0.36), 1.5 - i as f32 * 0.09, light(Color32::from_rgb(255, 230, 210), k * (1.0 - i as f32 / 14.0)));
        }
    }

    let c = at(sun.x, sun.y) - vec2(lean * 5.0, 0.0);
    let size = (r.height() * 0.235).clamp(110.0, 260.0);
    let beat = 1.0 + 0.025 * (t * 0.7).sin();
    let a = art();
    let glow = |p: &Painter, c: Pos2, x: f32, y: f32, color| {
        p.image(a.glow.id(), Rect::from_center_size(c, vec2(x, y)), WHOLE, color);
    };
    glow(p, c, size * 9.0 * beat, size * 6.0 * beat, light(Color32::from_rgb(255, 84, 92), 0.42));
    glow(p, c, size * 3.6 * beat, size * 3.4 * beat, light(Color32::from_rgb(255, 150, 92), 0.5));
    let up = p.with_clip_rect(sky.intersect(p.clip_rect()));
    up.image(a.sun.id(), Rect::from_center_size(c, egui::Vec2::splat(size)), WHOLE, Color32::WHITE);

    for (speed, top, high, color, k) in [(0.0016, 0.02, 0.5, Color32::from_rgb(255, 120, 150), 0.30), (0.0031, 0.26, 0.5, Color32::from_rgb(255, 150, 120), 0.42)] {
        let u = t * speed + lean * 0.004 + top;
        let uv = Rect::from_min_max(pos2(u, 0.0), pos2(u + 0.85, 1.0));
        p.image(a.clouds.id(), Rect::from_min_max(at(0.0, top), at(1.0, top + high)), uv, light(color, k));
    }

    let water = Rect::from_min_max(at(0.0, HORIZON), r.max);
    bands(p, water, &[(0.0, [148, 52, 92]), (0.14, [92, 30, 84]), (0.5, [40, 17, 62]), (1.0, [18, 9, 36])]);
    for (pic, high, move_) in [(&a.far, 0.2, 7.0), (&a.near, 0.125, 15.0)] {
        let m = Rect::from_min_max(at(-0.03, HORIZON - high), at(1.03, HORIZON + 0.004)).translate(vec2(-lean * move_, 0.0));
        p.image(pic.id(), m, WHOLE, Color32::WHITE);
    }
    // the sun's path on the water
    for i in 0..46 {
        let k = ((i as f32 + 0.5) / 46.0).powf(1.5);
        let y = water.top() + k * water.height();
        let (q, n) = (chance(i + 400), t * (0.5 + chance(i + 500) * 0.7) + i as f32 * 1.7);
        let wide = size * (0.16 + k * 0.9) * (0.45 + 0.55 * n.sin().abs()) * (0.5 + q);
        let x = c.x + (chance(i + 600) - 0.5) * size * (0.2 + k * 1.5) + (n * 0.6).cos() * 9.0;
        p.line_segment([pos2(x - wide / 2.0, y), pos2(x + wide / 2.0, y)], Stroke::new(1.0 + k * 1.6, light(Color32::from_rgb(255, 168, 120), (1.0 - k * 0.75) * 0.5)));
    }
    for i in 0..26 {
        let k = chance(i + 700);
        let x = r.left() + (chance(i + 800) + t * 0.003 * (1.0 + k)).fract() * r.width();
        let wide = 30.0 + chance(i + 900) * 110.0;
        let y = water.top() + (0.06 + k * 0.94) * water.height();
        p.line_segment([pos2(x, y), pos2(x + wide, y)], Stroke::new(1.0, light(Color32::from_rgb(255, 120, 150), 0.16 * (0.5 + 0.5 * (t * 0.8 + i as f32).sin()))));
    }
}

/// The sun as it fills with light from below: how far a job is. None: nobody knows yet.
pub fn filling(p: &Painter, c: Pos2, size: f32, part: Option<f32>, t: f32) {
    let a = art();
    let r = Rect::from_center_size(c, egui::Vec2::splat(size));
    let k = part.unwrap_or(0.35 + 0.15 * (t * 2.0).sin());
    for (s, color, q) in [(3.4, Color32::from_rgb(255, 84, 110), 0.25 + 0.35 * k), (2.0, Color32::from_rgb(255, 150, 92), 0.15 + 0.5 * k)] {
        p.image(a.glow.id(), Rect::from_center_size(c, egui::Vec2::splat(size * s * (1.0 + 0.02 * (t * 1.6).sin()))), WHOLE, light(color, q));
    }
    p.image(a.sun.id(), r, WHOLE, Color32::from_rgba_unmultiplied(70, 40, 92, 235));
    // a small wave on top
    let n = 48;
    let mut m = Mesh::with_texture(a.sun.id());
    for i in 0..=n {
        let x = i as f32 / n as f32;
        let wave = if k >= 1.0 { 0.0 } else { ((x * 9.0 + t * 2.2).sin() + (x * 15.0 - t * 1.5).sin() * 0.5) * 0.011 };
        let y = (1.0 - k + wave).clamp(0.0, 1.0);
        for v in [y, 1.0] {
            m.vertices.push(egui::epaint::Vertex { pos: pos2(r.left() + x * size, r.top() + v * size), uv: pos2(x, v), color: Color32::WHITE });
        }
        if i > 0 {
            let q = i as u32 * 2;
            m.add_triangle(q - 2, q - 1, q);
            m.add_triangle(q - 1, q, q + 1);
        }
    }
    p.add(Shape::mesh(m));
    if part.is_none() {
        let points = (0..=24).map(|i| {
            let w = t * 2.4 + i as f32 * 0.05;
            c + vec2(w.cos(), w.sin()) * (size * 0.5 + 14.0)
        });
        p.add(Shape::line(points.collect(), Stroke::new(3.0, Color32::from_rgb(255, 190, 130))));
    }
}
