# ربط الشات بوت بنظام أي شركة

| الطريقة | مناسبة لـ | المجهود |
|---|---|---|
| ويدجت | أي موقع: WordPress، Shopify، موقع خاص | سطر واحد |
| API | تطبيق موبايل، CRM، بوت واتساب | مطوّر ليوم تقريباً |
| مزامنة قاعدة البيانات | المنتجات والأسعار اللي بتتغير | سكربت على سيرفر الشركة |
| Webhooks | إشعارات لنظام الشركة | رابط يستقبل |

## خطوات تسليم شركة جديدة

1. اعمل الشركة بـ `scripts/manage.py create` وابعت للمالك بيانات الدخول.
2. من **الإعدادات**: اسم المساعد، رسالة الترحيب، ووسيلة التواصل مع الدعم.
3. من **الملفات**: ارفع ملفات الشركة واستنى الحالة تبقى "جاهز".
4. من **تجربة المساعد**: جرّب 20 سؤال حقيقي وراجع المصادر.
5. من **الربط**: اختار الطريقة من تحت.
6. بعد أسبوع راجع **أسئلة المساعد ملقاش ليها إجابة** وارفع الناقص.

## 1. الويدجت

من صفحة **الربط** اعمل ويدجت، واكتب الموقع بالظبط زي `https://www.example.com`. `www` ومن غيرها موقعين مختلفين، فضيف الاتنين. بعدها حط السطر ده قبل `</body>`:

```html
<script src="https://chat.example.com/widget.js" data-key="pk_live_..." async></script>
```

المفتاح `pk_live_` عام ومفيش مشكلة إنه يظهر في الموقع. للواجهة الإنجليزي ضيف `data-lang="en"`. لو الموقع عنده Content-Security-Policy، اسمح بدومين الشات في `script-src` و`connect-src`.

## 2. الـ API

اعمل مفتاح من صفحة **الربط**، وخليه على سيرفر الشركة بس. الحد 120 طلب في الدقيقة لكل مفتاح.

```bash
curl https://chat.example.com/api/v1/integration/chat \
  -H "X-API-Key: sk_live_..." -H "Content-Type: application/json" \
  -d '{"question": "الشحن لأسيوط بكام؟", "user_id": "customer-42"}'
```

الرد فيه `answer` و`sources` و`grounded` و`conversation_id`. لو `grounded` بـ `false` يبقى المساعد ملقاش إجابة، ودي اللحظة المناسبة لتحويل العميل لموظف. ابعت `conversation_id` في السؤال اللي بعده عشان المحادثة تكمل، ومع نفس `user_id`.

| الطلب | الصلاحية | الوظيفة |
|---|---|---|
| `POST /integration/chat` | `chat` | سؤال. مع `"stream": true` الرد بييجي كلمة كلمة (SSE) |
| `POST /integration/documents` | `documents:write` | رفع ملف |
| `PUT /integration/documents/text` | `documents:write` | إضافة أو تحديث سجل برقمه عندك |
| `GET /integration/documents/{id}` | `documents:read` | حالة ملف |
| `DELETE /integration/documents?external_id=...` | `documents:write` | حذف سجل |

| الكود | معناه |
|---|---|
| 401 | المفتاح غلط أو ملغي أو منتهي |
| 403 | الصلاحية ناقصة أو حد الباقة خلص |
| 429 | طلبات كتير أو رسائل الشهر خلصت. لو فيه `Retry-After` استنى قده |
| 503 | الموديل مشغول أو واقف. جرّب تاني بعد شوية |

خلي المهلة عندك 300 ثانية. مثال PHP جاهز في [`examples/chat.php`](../examples/chat.php). ومواصفات كل المسارات على `/docs` في وضع التطوير.

## 3. مزامنة قاعدة البيانات

[`examples/sync_database.py`](../examples/sync_database.py) بيشتغل **عند الشركة**، بيقرا من قاعدتها بحساب قراءة فقط ويبعت النتيجة. كده كلمة سر قاعدتها مبتوصلش لينا أصلاً. عدّل `QUERY` و`describe()` وشغّله كل ساعة بـ cron أو Task Scheduler. الصفوف اللي متغيرتش مبتتفهرسش تاني، واللي اتمسحت بتتشال.

كل صف بيتحسب ملف من حد الباقة (الافتراضي 200)، فزوّده بـ `manage.py limits`.

## 4. Webhooks

الأحداث: `document.indexed` و`document.failed` و`question.unanswered`. الرابط لازم HTTPS وعلى عنوان عام.

كل طلب عليه توقيع في `X-Webhook-Signature`. اتحقق منه زي ما في [`examples/webhook_receiver.py`](../examples/webhook_receiver.py). لو الرابط مردش بـ 2xx بنحاول 3 مرات، فممكن الحدث يوصل مرتين: تجاهل أي `id` شفته قبل كده.

## نسخة خاصة على سيرفر الشركة

لو الشركة مش عايزة بياناتها تخرج، ثبّت نسخة كاملة عندها بنفس [`install.sh`](DEPLOYMENT.md). لو الـ Webhooks هتروح لنظام داخلي، فعّل `WEBHOOK_ALLOW_PRIVATE_NETWORKS=true` في النسخة دي بس.
