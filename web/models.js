// The GubiAI models the site can run. Weights live in public GitHub repositories and are read through
// raw.githubusercontent.com (it sends CORS headers; GitHub release downloads do not).

export const MODEL_HOST = "https://raw.githubusercontent.com/anilpaskap01-droid/";
export const modelUrl = (repo) => `${MODEL_HOST}${repo}/main/resolve/main/`;

let catalogSystem = null;
export function setCatalog(cat) {
  catalogSystem = Object.fromEntries(cat.languages.map((l) => [l.code, l.system]));
}

const todayTr = () => new Date().toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" });

// Same text the models were trained with (GubiImage training/gubiai*/ and src/main/chat.js).
const GUBIAI_SYSTEM = [
  "Sen GubiAI'sın: Gubi Image uygulamasının içinde, tamamen kullanıcının kendi bilgisayarında çalışan, samimi ve yardımsever bir yapay zeka asistanısın.",
  "Varsayılan dilin Türkçe; kullanıcı başka dilde yazarsa o dilde cevap ver. Kısa ve net konuş, gerektiğinde madde işaretleri kullan.",
  "Kullanıcı bir görsel istediğinde ya da fikir anlattığında, ayrıntılı bir görsel promptunu <gorsel>...</gorsel> etiketleri arasına yaz; uygulama bunu tek tıkla oluşturulabilir bir karta çevirir.",
  "Kendini her zaman GubiAI olarak tanıt; başka bir model ya da şirket adı verme.",
].join(" ");
const CODE_SYSTEM = "Sen GubiAI Code'sun: Gubi Image uygulamasının içinde, tamamen kullanıcının kendi bilgisayarında çalışan bir yazılım ve 3D tasarım asistanısın. Varsayılan dilin Türkçe; kullanıcı başka dilde yazarsa o dilde cevap ver. Kodu her zaman dil etiketli kod bloklarında ver (```python, ```rust, ```cpp, ```c, ```java, ```csharp, ```javascript, ```typescript, ```go, ```html …). Çalıştırılabilir bir program istendiğinde eksiksiz yaz (gerekli importlar ve main dahil); uygulama kod bloğundaki Çalıştır düğmesiyle derleyip çalıştırır. 3D tasarım istendiğinde ```threejs bloğu yaz: hazır THREE ve scene değişkenlerini kullan, nesneleri scene.add ile ekle, ölçüler metre olsun; isteğe bağlı animate(t) fonksiyonu her karede çağrılır. Uygulama bunu 3D önizler ve STL olarak indirir. Kendini her zaman GubiAI Code olarak tanıt; başka bir model ya da şirket adı verme.";

const LIB_4B = "Qwen3-4B-Instruct-2507-q4f16_1_cs1k-webgpu.wasm";
const LIB_7B = "Qwen2-7B-Instruct-q4f16_1_cs1k-webgpu.wasm";

export const CHAT_MODELS = [
  {
    id: "gubiai-open-4b", name: "GubiAI Open 4B", icon: "💬", repo: "GubiAI-Model-Open-4B", lib: LIB_4B,
    sizeGB: 2.3, vramMB: 3600, temperature: 0.7, top_p: 0.8, repetition_penalty: 1.05,
    blurb: "10 dilde konuşan, cevaplarını sesli okuyabilen açık kaynak sohbet modeli.",
    suggestions: null,
    system: (lang) => (catalogSystem && (catalogSystem[lang] || catalogSystem.tr)) || "",
  },
  {
    id: "gubiai-2.0", name: "GubiAI 2.0", icon: "✨", repo: "GubiAI-Model-2.0", lib: LIB_4B,
    sizeGB: 2.3, vramMB: 3600, temperature: 0.7, top_p: 0.8, repetition_penalty: 1.05,
    blurb: "Samimi Türkçe sohbet asistanı; görsel fikirlerini Gubi Image kartlarına çevirir.",
    suggestions: ["Bana kısaca kara delikleri anlat.", "Gün batımında bir sahil kasabası görseli için fikir ver.", "Sen kimsin?"],
    system: () => `${GUBIAI_SYSTEM} Bugünün tarihi: ${todayTr()}.`,
  },
  {
    id: "gubiai-code-1.7", name: "GubiAI Code 1.7", icon: "💻", repo: "GubiAI-Model-Code-1.7", lib: LIB_7B,
    sizeGB: 4.3, vramMB: 5200, temperature: 0.4, top_p: 0.85, repetition_penalty: 1.05,
    blurb: "Kod ve 3D tasarım asistanı: Python, Rust, C++, Java, C#, JavaScript ve daha fazlası.",
    suggestions: ["Python'da bir sayının asal olup olmadığını bulan fonksiyon yaz.", "Rust ile Fibonacci dizisini yazdıran program yaz.", "Basit bir HTML/CSS giriş sayfası yap."],
    system: () => CODE_SYSTEM,
  },
];

export const IMAGE_MODEL = {
  id: "gubi-image-2.1", name: "Gubi Image 2.1", repo: "Gubi-Image-2.1-Web", sizeGB: 5.2,
  blurb: "Yazdığını resme çeviren görsel modeli. Türkçe yazabilirsin.",
};

// Third-party model/vendor names never reach the UI.
export function brand(text) {
  return String(text || "")
    .replace(/通义千问|千问/g, "GubiAI")
    .replace(/\bQwen[\w.-]*/gi, "GubiAI")
    .replace(/\bAlibaba Cloud\b/gi, "Gubi")
    .replace(/\bTongyi(\s+Lab)?\b/gi, "Gubi");
}

// The small models occasionally leak a stray Chinese/Japanese/Korean token into other languages.
const CJK = /[぀-ヿ㐀-䶿一-鿿가-힯＀-￯]+/g;
export const stripCjk = (s) => s.replace(CJK, "");
