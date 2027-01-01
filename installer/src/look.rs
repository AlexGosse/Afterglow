//! Colors, letters and the few building blocks that every page uses.
use eframe::egui::{self, Painter, pos2, Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, Frame, Margin, Response, RichText, Rect, Sense, Shadow, Stroke, TextStyle, Ui, Vec2, vec2};
use crate::scene::{art, light};
use std::sync::Arc;

pub const BACK: Color32 = Color32::from_rgb(24, 15, 42);
pub const CARD: Color32 = Color32::from_rgb(41, 27, 64);
/// smoked glass
pub const GLASS: Color32 = Color32::from_rgba_premultiplied(18, 8, 33, 186);
pub const EDGE: Color32 = Color32::from_rgba_premultiplied(52, 42, 48, 52);
pub const LINE: Color32 = Color32::from_rgb(106, 72, 130);
pub const TEXT: Color32 = Color32::from_rgb(246, 236, 232);
pub const SOFT: Color32 = Color32::from_rgb(214, 194, 220);
pub const WARM: Color32 = Color32::from_rgb(255, 146, 96);
pub const PINK: Color32 = Color32::from_rgb(255, 104, 150);
pub const GOOD: Color32 = Color32::from_rgb(124, 220, 160);
pub const WARN: Color32 = Color32::from_rgb(255, 206, 112);
pub const BAD: Color32 = Color32::from_rgb(255, 128, 128);

pub fn bold() -> FontFamily {
    FontFamily::Name("bold".into())
}

pub fn set(ctx: &egui::Context) {
    let mut f = FontDefinitions::default();
    f.font_data.insert("text".into(), Arc::new(FontData::from_static(include_bytes!("../assets/outfit-text.ttf"))));
    f.font_data.insert("bold".into(), Arc::new(FontData::from_static(include_bytes!("../assets/outfit-bold.ttf"))));
    let others = f.families.get(&FontFamily::Proportional).cloned().unwrap_or_default();
    f.families.entry(FontFamily::Proportional).or_default().insert(0, "text".into());
    let mut b = vec!["bold".to_string()];
    b.extend(others);
    f.families.insert(bold(), b);
    ctx.set_fonts(f);
    ctx.set_theme(egui::Theme::Dark);
    ctx.all_styles_mut(|s| {
        for (k, size) in [(TextStyle::Body, 15.0), (TextStyle::Button, 15.0), (TextStyle::Small, 12.5)] {
            s.text_styles.insert(k, FontId::proportional(size));
        }
        s.text_styles.insert(TextStyle::Heading, FontId::new(38.0, bold()));
        s.spacing.item_spacing = vec2(10.0, 8.0);
        s.spacing.button_padding = vec2(14.0, 7.0);
        s.spacing.interact_size.y = 30.0;
        let v = &mut s.visuals;
        v.panel_fill = Color32::TRANSPARENT;
        v.window_fill = CARD;
        v.window_stroke = Stroke::new(1.0, LINE);
        v.extreme_bg_color = Color32::from_rgb(18, 11, 32);
        v.selection.bg_fill = WARM.gamma_multiply(0.5);
        v.selection.stroke = Stroke::new(1.0, TEXT);
        v.hyperlink_color = WARM;
        v.override_text_color = Some(TEXT);
        for w in [&mut v.widgets.inactive, &mut v.widgets.hovered, &mut v.widgets.active, &mut v.widgets.open, &mut v.widgets.noninteractive] {
            w.corner_radius = CornerRadius::same(12);
        }
        for (w, fill, line) in [
            (&mut v.widgets.inactive, Color32::from_rgba_premultiplied(44, 30, 50, 60), Color32::from_rgba_premultiplied(74, 58, 72, 76)),
            (&mut v.widgets.hovered, Color32::from_rgba_premultiplied(92, 48, 58, 110), WARM),
            (&mut v.widgets.active, Color32::from_rgba_premultiplied(140, 70, 70, 170), WARM),
            (&mut v.widgets.open, Color32::from_rgba_premultiplied(60, 36, 56, 80), WARM),
        ] {
            w.bg_fill = fill;
            w.weak_bg_fill = fill;
            w.bg_stroke = Stroke::new(1.0, line);
        }
        v.widgets.noninteractive.bg_stroke = Stroke::new(1.0, LINE);
    });
}

pub fn strong(t: impl Into<String>) -> RichText {
    RichText::new(t).family(bold())
}

pub fn soft(t: impl Into<String>) -> RichText {
    RichText::new(t).color(SOFT)
}

pub fn title(ui: &mut Ui, t: &str, below: &str) {
    let g = ui.painter().layout_no_wrap(t.into(), FontId::new(38.0, bold()), TEXT);
    let (r, _) = ui.allocate_exact_size(g.size() + vec2(0.0, 2.0), Sense::hover());
    // a soft light behind the words
    ui.painter().image(art().glow.id(), r.expand2(vec2(60.0, 34.0)), WHOLE, light(PINK, 0.22));
    ui.painter().galley(r.min + vec2(0.0, 2.0), ui.painter().layout_no_wrap(t.into(), FontId::new(38.0, bold()), Color32::from_black_alpha(110)), TEXT);
    ui.painter().galley(r.min, g, TEXT);
    ui.add_space(-4.0);
    ui.label(RichText::new(below).color(Color32::from_rgb(246, 222, 226)).size(16.5));
    ui.add_space(10.0);
}

const WHOLE: Rect = Rect { min: pos2(0.0, 0.0), max: pos2(1.0, 1.0) };

pub fn decode(png: &[u8]) -> Option<egui::ColorImage> {
    let i = image::load_from_memory_with_format(png, image::ImageFormat::Png).ok()?.to_rgba8();
    Some(egui::ColorImage::from_rgba_unmultiplied([i.width() as usize, i.height() as usize], &i))
}

fn shine(r: Rect, c: u8, size: u8, color: Color32) -> egui::Shape {
    Shadow { offset: [0, 0], blur: size, spread: 1, color }.as_shape(r, CornerRadius::same(c)).into()
}

/// Dark glass with light on its upper edge.
pub fn glass(p: &Painter, r: Rect, c: u8) {
    p.add(Shadow { offset: [0, 8], blur: 26, spread: 0, color: Color32::from_black_alpha(80) }.as_shape(r, CornerRadius::same(c)));
    p.rect_filled(r, CornerRadius::same(c), GLASS);
    p.rect_stroke(r, CornerRadius::same(c), Stroke::new(1.0, EDGE), egui::StrokeKind::Inside);
    let q = c as f32;
    p.line_segment([r.left_top() + vec2(q, 0.5), r.right_top() + vec2(-q, 0.5)], Stroke::new(1.0, light(Color32::from_rgb(255, 206, 196), 0.3)));
}

/// The evening colors with a glow: what is chosen, and the one thing to do next.
pub fn sunset(p: &Painter, r: Rect, c: u8, hot: f32) {
    p.add(shine(r, c, (22.0 + 14.0 * hot) as u8, Color32::from_rgb(255, 112, 104).gamma_multiply(0.5 + 0.4 * hot)));
    p.add(egui::epaint::RectShape::filled(r, CornerRadius::same(c), Color32::WHITE).with_texture(art().gradient.id(), WHOLE));
    p.rect_stroke(r, CornerRadius::same(c), Stroke::new(1.2, Color32::from_rgba_unmultiplied(255, 240, 214, 130 + (110.0 * hot) as u8)), egui::StrokeKind::Inside);
}

pub fn card<R>(ui: &mut Ui, add: impl FnOnce(&mut Ui) -> R) -> R {
    let back = ui.painter().add(egui::Shape::Noop);
    let r = Frame::new().inner_margin(Margin::symmetric(22, 18)).show(ui, |ui| {
        ui.set_width(ui.available_width());
        add(ui)
    });
    // the glass goes behind, now that its size is known
    let (q, c) = (r.response.rect, CornerRadius::same(20));
    let all = vec![
        Shadow { offset: [0, 8], blur: 26, spread: 0, color: Color32::from_black_alpha(80) }.as_shape(q, c).into(),
        egui::Shape::rect_filled(q, c, GLASS),
        egui::Shape::rect_stroke(q, c, Stroke::new(1.0, EDGE), egui::StrokeKind::Inside),
        egui::Shape::line_segment([q.left_top() + vec2(20.0, 0.5), q.right_top() + vec2(-20.0, 0.5)], Stroke::new(1.0, light(Color32::from_rgb(255, 206, 196), 0.3))),
    ];
    ui.painter().set(back, egui::Shape::Vec(all));
    ui.add_space(8.0);
    r.inner
}

/// A button in the evening colors when it is the thing to do or the choice that was made.
fn bright(ui: &mut Ui, text: &str, size: f32, least: Vec2, on: bool, lit: bool) -> Response {
    let g = ui.painter().layout_no_wrap(text.into(), FontId::new(size, bold()), Color32::PLACEHOLDER);
    let want = vec2(g.size().x + 40.0, g.size().y + 12.0).max(least);
    let (r, x) = ui.allocate_exact_size(want, if on { Sense::click() } else { Sense::hover() });
    x.widget_info(|| egui::WidgetInfo::labeled(egui::Role::Button, on, text));
    let hot = ui.ctx().animate_bool(x.id, on && (x.hovered() || x.has_focus()));
    let p = ui.painter();
    let c = (r.height() / 2.0).min(20.0) as u8;
    if lit && on {
        sunset(p, r.expand(hot * 1.5), c, hot);
    } else {
        p.rect_filled(r, CornerRadius::same(c), Color32::from_rgba_premultiplied(44, 30, 50, 60));
        p.rect_stroke(r, CornerRadius::same(c), Stroke::new(1.0, if hot > 0.5 { WARM } else { EDGE }), egui::StrokeKind::Inside);
    }
    let at = r.center() - g.size() / 2.0;
    let ink = if !on { SOFT.gamma_multiply(0.6) } else { Color32::WHITE };
    if lit && on {
        p.galley_with_override_text_color(at + vec2(0.0, 1.5), g.clone(), Color32::from_rgba_unmultiplied(70, 4, 40, 130));
    }
    p.galley_with_override_text_color(at, g, ink);
    if on { x.on_hover_cursor(egui::CursorIcon::PointingHand) } else { x }
}

/// The one thing to do next.
pub fn main_button(ui: &mut Ui, text: &str, on: bool) -> Response {
    bright(ui, text, 18.0, vec2(170.0, 46.0), on, true)
}

/// A choice among several, as a row of buttons.
pub fn choice(ui: &mut Ui, text: &str, on: bool) -> Response {
    bright(ui, text, 16.0, vec2(96.0, 38.0), true, on)
}

#[derive(Clone, Copy, PartialEq)]
pub enum Mark {
    Good,
    Warn,
    Bad,
    Open,
    Note,
}

impl Mark {
    pub fn color(self) -> Color32 {
        match self {
            Mark::Good => GOOD,
            Mark::Warn => WARN,
            Mark::Bad => BAD,
            Mark::Open | Mark::Note => SOFT,
        }
    }
}

/// A round sign, drawn and not written, so that no font has to have it.
pub fn mark(ui: &mut Ui, m: Mark) {
    let (r, _) = ui.allocate_exact_size(Vec2::splat(22.0), Sense::hover());
    let (p, c) = (ui.painter(), r.center());
    let color = m.color();
    let ink = Stroke::new(2.2, BACK);
    if m == Mark::Open {
        p.circle_stroke(c, 9.0, Stroke::new(2.0, color));
        return;
    }
    p.circle_filled(c, 10.0, color);
    match m {
        Mark::Good => {
            p.line_segment([c + vec2(-4.5, 0.5), c + vec2(-1.3, 3.8)], ink);
            p.line_segment([c + vec2(-1.3, 3.8), c + vec2(4.8, -3.4)], ink);
        }
        Mark::Warn => {
            p.line_segment([c + vec2(0.0, -5.0), c + vec2(0.0, 1.5)], ink);
            p.circle_filled(c + vec2(0.0, 4.8), 1.4, BACK);
        }
        Mark::Bad => {
            p.line_segment([c + vec2(-3.6, -3.6), c + vec2(3.6, 3.6)], ink);
            p.line_segment([c + vec2(3.6, -3.6), c + vec2(-3.6, 3.6)], ink);
        }
        _ => {
            p.line_segment([c + vec2(0.0, -1.0), c + vec2(0.0, 5.0)], ink);
            p.circle_filled(c + vec2(0.0, -4.8), 1.4, BACK);
        }
    }
}

pub fn tag(ui: &mut Ui, text: &str, color: Color32) {
    Frame::new().fill(color.gamma_multiply(0.22)).corner_radius(CornerRadius::same(7)).inner_margin(Margin::symmetric(8, 2)).show(ui, |ui| {
        ui.add(egui::Label::new(RichText::new(text).size(12.5).color(color).family(bold())).selectable(false));
    });
}
