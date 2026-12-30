/** One place for every call to the FastAPI backend. */
const API = "/api/v1";
const KEY = "token";
let memory: string | null = null; // used when the browser blocks storage

export const token = {
  get(): string | null { try { return sessionStorage.getItem(KEY); } catch { return memory; } },
  set(value: string | null) {
    memory = value;
    try { if (value) sessionStorage.setItem(KEY, value); else sessionStorage.removeItem(KEY); } catch { /* private mode */ }
  },
};

const MESSAGES: Record<string, string> = {
  "Invalid credentials": "بيانات الدخول غير صحيحة.",
  "Tenant slug already exists": "كود الشركة مستخدم. اختر كوداً آخر.",
  "Two-step code required": "اكتب رمز التحقق من تطبيق المصادقة.",
  "The two-step code is wrong": "رمز التحقق غير صحيح. انتظر الرمز التالي وجرّبه.",
  "Start the setup again": "ابدأ التفعيل من جديد.",
  "Registration is closed": "التسجيل مغلق حالياً. تواصل معنا لإنشاء حسابك.",
  "Too many requests, please try again later": "محاولات كثيرة. انتظر قليلاً ثم حاول مرة أخرى.",
  "The monthly message limit has been reached": "وصلت إلى حد الرسائل الشهري.",
  "Your plan's document limit has been reached": "وصلت إلى الحد الأقصى لعدد الملفات.",
  "Your plan's storage limit has been reached": "نفدت مساحة التخزين المتاحة.",
  "The assistant is busy, please try again in a minute": "المساعد مشغول. حاول بعد دقيقة.",
  "The assistant is temporarily unavailable, please try again": "المساعد غير متاح الآن. حاول بعد قليل.",
  "The AI service is unavailable": "خدمة النموذج متوقفة. تأكد أن Ollama يعمل.",
  "The current password is wrong": "كلمة المرور الحالية غير صحيحة.",
  "A user with this email already exists in this tenant": "يوجد مستخدم بهذا البريد.",
  "The website address is not valid": "عنوان الموقع غير صحيح. اكتبه هكذا: https://www.example.com",
  "This website was already added": "هذا الموقع مضاف من قبل.",
  "At most 3 websites are allowed": "يمكنك إضافة 3 مواقع كحد أقصى.",
  "The website did not answer": "الموقع لا يستجيب. تأكد من العنوان.",
  "The host name could not be resolved": "هذا النطاق غير موجود. راجع العنوان.",
  "The address points to a private network": "هذا العنوان على شبكة داخلية وغير مسموح به.",
  "No readable text was found. The pages may be built by JavaScript only": "لم نجد نصاً مقروءاً. قد تكون الصفحات مبنية بالجافاسكربت فقط.",
  "The webhook address points to a private network": "هذا العنوان على شبكة داخلية وغير مسموح به.",
  "The webhook URL must start with https://": "يجب أن يبدأ الرابط بـ https://",
  "The webhook host name could not be resolved": "هذا النطاق غير موجود. راجع الرابط.",
};

export function explain(detail: unknown): string {
  if (Array.isArray(detail)) return "راجع البيانات: " + detail.map(d => `${d.loc.at(-1)}: ${d.msg}`).join("، ");
  if (typeof detail === "string") {
    if (detail.startsWith("This file was already uploaded")) return "هذا الملف مرفوع من قبل.";
    return MESSAGES[detail] ?? detail;
  }
  return "حدث خطأ غير متوقع.";
}

/** Turns the server's technical reason (sent only on a local install) into what to do. */
function why(reason?: string): string | undefined {
  if (!reason) return;
  const model = /Model '(.+?)' is not installed/.exec(reason)?.[1];
  if (model) return `النموذج ${model} غير مثبّت. افتح الطرفية واكتب: ollama pull ${model}`;
  if (reason.startsWith("Cannot reach Ollama")) return "برنامج Ollama مغلق. افتحه ثم حاول مرة أخرى.";
  if (reason.includes("timed out")) return "استغرق النموذج وقتاً أطول من المسموح. أغلق البرامج الثقيلة وحاول مرة أخرى.";
  if (reason.includes("dimension")) return "تغيّر نموذج الفهرسة بعد رفع الملفات. اضغط \"إعادة القراءة\" لكل ملف.";
  return `تعذّر الرد. السبب: ${reason}`;
}

async function request(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  const current = token.get();
  if (current) headers.Authorization = `Bearer ${current}`;
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }

  let response: Response;
  try { response = await fetch(API + path, { method, headers, body: payload }); }
  catch { throw new Error("لا يوجد اتصال بالخادم."); }
  if (response.status === 401 && current) {
    token.set(null);
    location.assign("/login/?expired=1");
    throw new Error("انتهت الجلسة. سجّل الدخول مرة أخرى.");
  }
  if (!response.ok) throw new Error(explain((await response.json().catch(() => ({}))).detail));
  return response;
}

export async function api<T = unknown>(method: string, path: string, body?: unknown): Promise<T> {
  return (await request(method, path, body)).json();
}

export type ChatEvent =
  | { event: "status"; data: { stage: "searching" | "waiting" | "loading" | "writing" } }
  | { event: "token"; data: { text: string } }
  | { event: "done"; data: Answer }
  | { event: "error"; data: { detail: string; reason?: string } };

export async function streamChat(body: unknown, on: (e: ChatEvent) => void) {
  const reader = (await request("POST", "/chat/stream", body)).body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    for (let end; (end = buffer.indexOf("\n\n")) >= 0;) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const event = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (!event || !data) continue;
      const parsed = { event, data: JSON.parse(data) } as ChatEvent;
      if (parsed.event === "error") throw new Error(why(parsed.data.reason) ?? explain(parsed.data.detail));
      on(parsed);
    }
  }
}

export type User = { id: number; name: string; email: string; role: "owner" | "admin" | "member"; is_active: boolean; mfa_enabled: boolean };
export type Tenant = { name: string; assistant_name: string; welcome_message: string; instructions: string; support_contact: string };
export type Source = { index: number; filename: string; page: number | null; snippet: string; cited: boolean };
export type Answer = { conversation_id: number | null; message_id: number | null; answer: string; sources: Source[]; latency_ms: number; cached: boolean };
export type Message = { id: number; role: "user" | "assistant"; content: string; sources: Source[] | null };
export type Doc = { id: number; original_filename: string; status: string; size_bytes: number; chunk_count: number; created_at: string; error_message: string | null };

const locale = "ar-EG-u-nu-latn";
export const num = (n: number, digits = 0) => n.toLocaleString(locale, { maximumFractionDigits: digits });
export const seconds = (ms: number) => `${num(ms / 1000, 1)} ث`;
export const fileSize = (b: number) => (b >= 1048576 ? `${num(b / 1048576, 1)} م.ب` : `${num(Math.ceil(b / 1024))} ك.ب`);
export const when = (iso: string | null) =>
  iso ? new Date(/[Z+]/.test(iso.slice(10)) ? iso : iso + "Z").toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" }) : "—";
