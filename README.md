<img src="docs/brand/saedni-logo-ar-on-light.svg" height="64" alt="ساعدني">

# ساعدني (Saedni)

من تطوير [NextMind.ai](https://nextmindai.net).

منصة شات بوت متعددة الشركات. كل شركة بترفع ملفاتها، والمساعد بيرد منها بس ومعاه المصدر. الموديل بيشتغل محلياً على CPU من غير GPU ومن غير Docker، وبيانات العملاء مبتخرجش من السيرفر.

![الصفحة الرئيسية](docs/images/home.webp)

| الدليل | لإيه |
|---|---|
| [docs/SYSTEM_REPORT.md](docs/SYSTEM_REPORT.md) | **ابدأ من هنا:** السيستم كله، وإزاي الواجهة والسيرفر والموديل متوصلين |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | النشر على سيرفر، اختيار الموديل، السرعة، النسخ الاحتياطي |
| [docs/INTEGRATION.md](docs/INTEGRATION.md) | ربط أي شركة: ويدجت، API، مزامنة قاعدة بيانات، Webhooks |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | المعمارية، الأمان، والحدود المعروفة |
| [docs/CHANGES.md](docs/CHANGES.md) | كل اللي اتغير في الإصدار 1.0 |

## التشغيل على جهازك (Windows)

ثبّت Python (3.12 الأفضل) و[Ollama](https://ollama.com/download)، وبعدها **دبل كليك على `start.bat`**، أو:

```bat
python start.py
```

بيجهّز المكتبات وملف `.env` وقاعدة البيانات، يشغّل Ollama، ينزّل الموديل الناقص، ويفتح المتصفح. لو حصلت مشكلة بيكتب سببها وحلها، وكل التفاصيل في `storage\server.log`.

لتغيير الموديل عدّل `LLM_MODEL` في `.env` وشغّله تاني.

<details><summary>التشغيل اليدوي</summary>

```bat
ollama pull qwen2.5:3b
ollama pull bge-m3
python -m venv venv
venv\Scripts\activate
pip install -r requirements-dev.txt
python scripts\setup_dev.py
python -m uvicorn app.main:app
```

</details>

افتح <http://localhost:8000>، اعمل حساب لشركتك، ارفع ملف، واسأل. على Linux أو macOS الفرق الوحيد هو `source venv/bin/activate`.

`setup_dev.py` بيعمل ملف `.env` بمفتاح عشوائي ويستخدم SQLite، فمش محتاج PostgreSQL للتجربة. لو عندك PostgreSQL استخدم `--postgres`. لو عندك `.env` قديم مش بيلمسه؛ راجع [CHANGES](docs/CHANGES.md#الترقية-من-النسخة-القديمة).

## الاختبار

```bat
python -m pytest                    :: الاختبارات الآلية، من غير Ollama
python scripts\smoke_test.py        :: دورة كاملة على السيرفر وهو شغال
python scripts\benchmark.py         :: سرعة الموديل على جهازك
python scripts\fake_ollama.py       :: بديل لـ Ollama لتجربة الواجهة من غير موديل
```

## الموقع (Next.js)

الموقع ولوحة التحكم في `frontend/`، والنسخة المبنية جاهزة في `app/web` وبيقدمها FastAPI. يعني **التشغيل مش محتاج Node**، ومحتاجه بس لو هتعدّل التصميم أو الكلام:

```bat
cd frontend
npm install
npm run dev        :: http://localhost:3000 والسيرفر شغال على 8000
npm run build      :: يبني ويحدّث app/web
```

| عايز تغيّر | الملف |
|---|---|
| الاسم ورقم الواتساب والإيميل | `frontend/lib/site.ts` |
| كلام الصفحة الرئيسية (عربي وإنجليزي) | `frontend/lib/landing.ts` |
| الألوان والخطوط | أول `frontend/app/globals.css` |
| اللوجو | `frontend/components/logo.tsx` وملفاته في `docs/brand` |

## الهيكل

```text
app/
  api/          المسارات: بتتأكد من الصلاحية وتنادي الخدمات
  core/         الإعدادات، التشفير، حدود الاستخدام، حماية الطلبات
  services/     منطق الشغل: المحادثة، الفهرسة، الطابور، Webhooks، Ollama
  models/       جداول قاعدة البيانات
  schemas/      شكل الطلبات والردود
  web/          الموقع المبني. متعدّلوش بإيدك، عدّل frontend/
  worker.py     عملية الخلفية
frontend/       الموقع ولوحة التحكم (Next.js)
deploy/         سكربت التثبيت، systemd، Nginx، النسخ الاحتياطي
connector/      ربط قاعدة بيانات الشركة
examples/       أمثلة ربط جاهزة
migrations/  scripts/  tests/
```

All rights reserved. Commercial use and distribution require authorization from the project owner.
