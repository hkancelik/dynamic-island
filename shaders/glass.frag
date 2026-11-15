#version 440
// Liquid Glass malzemesi (Dynamic Island). docs/liquid-glass.md'de açıklanan fizik:
// yuvarlatılmış dikdörtgenin işaretli uzaklık alanından (SDF) bir kenar profili ("bezel") çıkar,
// yüzey normalinden Snell yasasıyla kırılma ofseti hesapla, arka planı o ofsetle örnekle.
// Derleme: shaders/build.sh  →  glass.frag.qsb
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;          // öğenin boyutu (px)
    vec4 radii;         // köşe yarıçapları: sol-üst, sağ-üst, sağ-alt, sol-alt (px)
    vec4 tint;          // rgb: ton rengi, a: ton yoğunluğu
    vec4 glowColor;     // rgb: içeriden aydınlanma rengi, a: şiddeti (basınca)
    vec2 glowPos;       // aydınlanmanın merkezi (öğe içi px)
    vec2 lightDir;      // ışığa doğru birim vektör (y aşağı)
    vec4 backRect;      // arka plan dokusunda bu öğenin kapladığı dikdörtgen (uv: x, y, w, h)
    float bezel;        // kenar profilinin genişliği (px)
    float thickness;    // cam kalınlığı (px)
    float ior;          // kırılma indisi (1,5)
    float lens;         // 0..1 mercek şiddeti (materialization)
    float frost;        // 0..1 buzlu (bulanık) arka plan karışımı
    float rim;          // özel parlama şiddeti
    float saturation;   // doygunluk çarpanı
    float lift;         // taban parlaklık kayması
    float chroma;       // renk ayrışması (0 = yok)
    float bodyAlpha;    // camın gövde saydamlığı (1 = opak)
    float adapt;        // 0..1 arka plana uyum (açık zeminde koyulaş, koyuda açıl)
    float bodyCap;      // gövde iç yüzeyinin azami parlaklığı (luma); 1 = sınır yok. Yazı kontrastı tabanı
    vec4 pointer;       // xy: imleç (öğe içi px), z: şiddet 0..1, w: etki yarıçapı (px)
    vec4 rippleA;       // xy: dalga merkezi (px), z: ilerleme 0..1 (>=1: yok), w: genlik (px)
    vec4 rippleB;
};
layout(binding = 1) uniform sampler2D backdrop;       // keskin arka plan
layout(binding = 2) uniform sampler2D backdropBlur;   // bulanık arka plan

float sdRoundBox(vec2 p, vec2 halfSize, vec4 r) {
    float rad = (p.x > 0.0) ? ((p.y > 0.0) ? r.z : r.y) : ((p.y > 0.0) ? r.w : r.x);
    rad = min(rad, min(halfSize.x, halfSize.y));
    vec2 q = abs(p) - halfSize + rad;
    return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - rad;
}

// su halkası: merkezden yayılan dalga. xy: kırılma ofseti (px), z: parlaklık
vec3 rippleAt(vec4 r, vec2 px) {
    if (r.z >= 1.0 || r.w <= 0.0) return vec3(0.0);
    vec2 v = px - r.xy;
    float l = length(v);
    vec2 dir = (l > 0.001) ? v / l : vec2(0.0);
    float R = r.z * 170.0;
    float w = 12.0 + r.z * 18.0;
    float x = (l - R) / w;
    float fade = (1.0 - r.z) * (1.0 - r.z);
    float prof = sin(x * 3.2) * exp(-x * x);
    return vec3(dir * prof * r.w * fade, prof * fade);
}

float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

void main() {
    vec2 px = qt_TexCoord0 * size;
    vec2 halfSize = size * 0.5;
    vec2 p = px - halfSize;

    float sd = sdRoundBox(p, halfSize, radii);
    float coverage = 1.0 - smoothstep(-0.75, 0.75, sd);
    if (coverage <= 0.0) { fragColor = vec4(0.0); return; }

    // dış yöne bakan birim vektör: SDF'nin gradyanı (sonlu farklar)
    float e = 0.75;
    vec2 n = vec2(sdRoundBox(p + vec2(e, 0.0), halfSize, radii) - sdRoundBox(p - vec2(e, 0.0), halfSize, radii),
                  sdRoundBox(p + vec2(0.0, e), halfSize, radii) - sdRoundBox(p - vec2(0.0, e), halfSize, radii));
    n = (length(n) > 1e-4) ? normalize(n) : vec2(0.0, -1.0);

    float d = max(-sd, 0.0);                       // kenardan içeri uzaklık (px)
    float B = max(bezel, 1.0);
    float t = clamp(d / B, 0.0, 1.0);

    // squircle kenar profili ve eğimi
    float omt = 1.0 - t;
    float omt4 = omt * omt * omt * omt;
    float h = thickness * pow(max(1.0 - omt4, 1e-4), 0.25);
    float slope = thickness / B * (omt * omt * omt) / pow(max(1.0 - omt4, 1e-3), 0.75);
    slope = min(slope, 5.0);

    // yüzey normali ve Snell kırılması
    vec3 N = normalize(vec3(n * slope, 1.0));
    vec3 R = refract(vec3(0.0, 0.0, -1.0), N, 1.0 / ior);
    float travel = h + 0.55 * thickness;
    vec2 disp = R.xy * (travel / max(-R.z, 0.2)) * lens;   // px cinsinden ofset
    vec3 rpA = rippleAt(rippleA, px);
    vec3 rpB = rippleAt(rippleB, px);
    disp += rpA.xy + rpB.xy;
    float ripLight = rpA.z + rpB.z;

    // arka planı kırılmış konumdan örnekle (üç kanal biraz farklı: renk ayrışması)
    vec2 uvR = clamp((px + disp * (1.0 - chroma)) / size, 0.002, 0.998);
    vec2 uvG = clamp((px + disp) / size, 0.002, 0.998);
    vec2 uvB = clamp((px + disp * (1.0 + chroma)) / size, 0.002, 0.998);
    vec2 mapR = backRect.xy + uvR * backRect.zw;
    vec2 mapG = backRect.xy + uvG * backRect.zw;
    vec2 mapB = backRect.xy + uvB * backRect.zw;
    vec3 sharp = vec3(texture(backdrop, mapR).r, texture(backdrop, mapG).g, texture(backdrop, mapB).b);
    vec3 soft = vec3(texture(backdropBlur, mapR).r, texture(backdropBlur, mapG).g, texture(backdropBlur, mapB).b);
    vec3 col = mix(sharp, soft, frost);

    // doygunluk ve uyarlanır parlaklık: koyu zeminde cam açılır, açık zeminde koyulaşır
    float L = luma(col);
    col = mix(vec3(L), col, saturation);
    float shift = lift + adapt * mix(0.10, -0.07, smoothstep(0.30, 0.80, L));
    col += shift;

    // ton (düz dolgu değil: arka planın parlaklığına göre kayar)
    col = mix(col, tint.rgb * (0.55 + 0.9 * L), tint.a);

    // okunaklılık tabanı: kenar bandından uzak iç yüzeyin parlaklığı bodyCap'i aşmaz (renk korunur).
    // Üstündeki yazı imlecin nerede olduğundan bağımsız aynı kontrastı alır; parıltı kenarda kalır.
    float bodyW = smoothstep(0.15, 0.85, t);
    float Lc = luma(col);
    float capL = mix(1.0, bodyCap, bodyW);
    col *= min(1.0, capL / max(Lc, 1e-3));

    // özel parlama: ışığa dönük yan güçlü, karşı yan hafif (ışık camın içinden geçip öbür kenardan çıkar)
    // imleç ışık kaynağı gibi davranır: kenar parıltısı ona döner, yakındaki kenar daha çok yanar
    float pdist = length(px - pointer.xy);
    float pl = pointer.z * exp(-(pdist * pdist) / (pointer.w * pointer.w));
    vec2 toPtr = pointer.xy - halfSize;
    vec2 ld = normalize(mix(normalize(lightDir), (length(toPtr) > 1.0) ? normalize(toPtr) : normalize(lightDir), pointer.z * 0.85));
    float lit = pow(max(dot(n, ld), 0.0), 1.4);
    float back = pow(max(dot(n, -ld), 0.0), 2.6) * 0.5;
    // dikliğe bağlı parıltı: 3B normalin eğimi (1 - N.z) kenar profilini izler, böylece parıltının
    // genişliği sabit piksel değil camın kenar genişliğiyle büyür; dışta 1 px'lik keskin çizgi tanımı verir
    float steep = 1.0 - N.z;
    float sheen = pow(steep, 2.5) * 0.8;
    float line = 1.0 - smoothstep(0.0, 1.7, d);
    float spec = (lit * 1.25 + back) * (sheen + line) * rim * (1.0 + 2.6 * pl);
    // Fresnel (Schlick): sığ açıda cam ortamı yansıtır. Ortam: yukarısı aydınlık gök, aşağısı çevrenin
    // biraz açılmış rengi (cam hiçbir kenarda gövdesinden kirli/gri görünmez)
    float F = 0.04 + 0.96 * pow(1.0 - N.z, 5.0);
    float sky = 0.5 - 0.5 * n.y;
    vec3 env = mix(col + 0.06, vec3(1.0), sky * 0.75);
    col = mix(col, env, F * rim * (0.45 + 0.9 * pl) * 0.6);
    // gölge yanındaki iç kenarda ince koyu çizgi (soğurma): açık zeminde camın sınırı okunur kalır
    float ring = smoothstep(0.6, 1.4, d) * (1.0 - smoothstep(1.4, 3.5, d));
    col *= 1.0 - ring * (0.06 + 0.16 * smoothstep(0.35, 0.85, L)) * (0.4 + 0.6 * pow(max(dot(n, -ld), 0.0), 1.2)) * rim;
    col += vec3(spec) * mix(vec3(1.0), tint.rgb + 0.35, 0.25);

    // imlecin altında yumuşak ışık lekesi ve dalga parıltısı
    // gövdedeki leke küçük ve sönük (0.075 → 0.022); asıl ışık kenarda (spec/fres). Gövdede ayrıca t ile söner
    col += vec3(pl * 0.022 * (1.0 - 0.6 * bodyW) + ripLight * 0.10) * mix(vec3(1.0), tint.rgb + 0.35, 0.25);

    // basınca içeriden aydınlanma
    float gr = max(min(size.x, size.y) * 0.9, 24.0);
    float g = glowColor.a * exp(-dot(px - glowPos, px - glowPos) / (gr * gr));
    col += glowColor.rgb * g * 0.40;

    // titreşim (dither): bulanık gradyanlarda 8 bitlik bantlaşmayı kırar
    col += (fract(sin(dot(px, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;

    float a = coverage * bodyAlpha;
    fragColor = vec4(clamp(col, 0.0, 1.0) * a, a) * qt_Opacity;
}
