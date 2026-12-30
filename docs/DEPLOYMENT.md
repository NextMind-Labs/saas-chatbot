# النشر على السيرفر

## المواصفات

| | الحد الأدنى | المناسب |
|---|---|---|
| المعالج | 4 أنوية، AVX2 | 8 أنوية أو أكتر |
| الرام | 8 جيجا مع `qwen3.5:2b` | 16 إلى 32 جيجا مع `qwen3.5:4b` |
| المساحة | 25 جيجا SSD | 60 جيجا SSD |
| النظام | Ubuntu 22.04 | Ubuntu 24.04 |

لازم صلاحية root (VPS أو سيرفر خاص). **الاستضافة المشتركة وcPanel مش هينفعوا**، لأن Ollama محتاج خدمة شغالة دايماً ورام محجوزة.

## التثبيت

ارفع المشروع على السيرفر، وبعدها:

```bash
sudo bash deploy/install.sh chat.example.com
```

السكربت بيثبّت PostgreSQL وNginx وOllama، ينزّل الموديلات، يولّد كلمات السر، ويشغّل الخدمات. لو عايز موديل معين اكتبه بعد الدومين. الوقت حوالي 15 إلى 40 دقيقة ومعظمه تحميل الموديلات. ينفع تشغّله تاني لتحديث الكود من غير ما البيانات تتأثر.

بعد ما الدومين يشاور على السيرفر:

```bash
sudo certbot --nginx -d chat.example.com
sudo saas-chatbot scripts/manage.py create "اسم الشركة" company-slug "اسم المالك" owner@company.com
```

متسجّلش دخول قبل ما HTTPS يشتغل، لأن كلمة السر هتتبعت مكشوفة. افتح في الجدار الناري المنافذ 22 و80 و443 بس. منافذ 8000 و5432 و11434 داخلية ولازم تفضل كده.

## اختيار الموديل والسرعة

| الموديل | الحجم | لمين |
|---|---|---|
| `qwen3.5:2b` | حوالي 3 جيجا | سيرفر ضعيف أو الأولوية للسرعة |
| `qwen3.5:4b` (الافتراضي) | حوالي 3.5 جيجا | أفضل توازن على CPU |
| `qwen3.5:9b` | حوالي 7 جيجا | 32 جيجا رام و16 نواة، ورد أبطأ بوضوح |

**الرخصة:** `qwen2.5:3b` رخصته للبحث والتقييم بس، والاستخدام التجاري محتاج إذن من Alibaba Cloud. `qwen3.5:4b` رخصته Apache 2.0. جرّب بأي واحد، بس بيع بموديل رخصته تسمح.

تقدير مبني على قياسات منشورة لسيرفر Xeon بـ 8 vCPU و31 جيجا رام: `qwen3.5:4b` بيقرا حوالي 60 توكن في الثانية ويكتب حوالي 11
([المصدر](https://computingforgeeks.com/run-nanbeige-4-3-3b-locally/)). السؤال العادي هنا بيوصل لحوالي 1300 توكن، يعني:

| الحالة | الوقت المتوقع |
|---|---|
| ترحيب أو سؤال اتسأل قبل كده | فوري |
| سؤال ملوش إجابة في الملفات | ثانية أو اتنين |
| أول كلمة في رد جديد (4b) | حوالي 20 ثانية |
| الرد الجديد كامل (4b) | حوالي 30 إلى 35 ثانية |

الأرقام دي تقدير، مش قياس على سيرفرك. قيس بنفسك، واقرا الردود كمان مش السرعة بس:

```bash
sudo saas-chatbot scripts/benchmark.py
sudo ollama pull qwen3.5:2b
sudo saas-chatbot scripts/benchmark.py qwen3.5:2b qwen3.5:4b
```

لو الرد بطيء، جرّب بالترتيب في `/etc/saas-chatbot/app.env`:

1. `CONTEXT_MAX_CHARS=1800` و`RETRIEVAL_TOP_K=3`. قراية السياق أكبر جزء من الوقت.
2. `LLM_NUM_THREAD` بعدد الأنوية الحقيقية، مش الـ threads.
3. `LLM_MODEL=qwen3.5:2b`.

وبعد أي تعديل: `sudo systemctl restart saas-chatbot-api saas-chatbot-worker`.

الموديل بيرد على سؤال واحد في المرة، والباقي بيستنى في طابور لحد 8، واللي بعدهم بتوصلهم رسالة "المساعد مشغول". يعني السيرفر ده مناسب لعشرات الأسئلة الجديدة في الساعة، مش مئات في نفس اللحظة.

## التشغيل اليومي

```bash
sudo saas-chatbot scripts/manage.py tenants                             # الشركات واستهلاكها
sudo saas-chatbot scripts/manage.py limits SLUG --messages 5000         # تغيير الباقة
sudo saas-chatbot scripts/manage.py suspend SLUG                        # إيقاف شركة
sudo saas-chatbot scripts/manage.py reset-password SLUG user@mail.com
systemctl status saas-chatbot-api saas-chatbot-worker ollama
journalctl -u saas-chatbot-api -f
curl http://127.0.0.1:8000/api/v1/health/ready
```

## النسخ الاحتياطي والاسترجاع

كل يوم 3:20 الصبح في `/var/backups/saas-chatbot`، وبيحتفظ بـ 14 يوم. النسخة على نفس السيرفر، فانقلها لمكان تاني بنفسك. فيها كلمات السر، فاحفظها مشفّرة.

```bash
sudo /opt/saas-chatbot/app/deploy/backup.sh        # نسخة دلوقتي

# الاسترجاع
sudo systemctl stop saas-chatbot-api saas-chatbot-worker
sudo mkdir -m 700 /root/restore
sudo tar -xzf /var/backups/saas-chatbot/STAMP.tar.gz -C /root/restore
sudo cat /root/restore/database.dump | sudo -u postgres pg_restore --clean --if-exists -d saas_chatbot
sudo rm -f /var/lib/saas-chatbot/storage/vectors.sqlite3-wal /var/lib/saas-chatbot/storage/vectors.sqlite3-shm
sudo cp -a /root/restore/tenants /root/restore/vectors.sqlite3 /var/lib/saas-chatbot/storage/
sudo chown -R saaschat:saaschat /var/lib/saas-chatbot
sudo systemctl start saas-chatbot-api saas-chatbot-worker
```

لو السيرفر جديد: شغّل `install.sh` الأول، وبعدها انقل قيمة `JWT_SECRET_KEY` من `app.env` القديم، وإلا مفاتيح الـ Webhooks هتتغير.

## قبل ما تفتحه للعملاء

- [ ] HTTPS شغال، و`/api/v1/health/ready` بيرد `ready`
- [ ] 20 سؤال حقيقي من عميل، والردود اتراجعت بإيد بشر
- [ ] نسخة احتياطية اتعمل لها استرجاع فعلي على سيرفر تاني
- [ ] رخصة الموديل اللي هتستخدمه تجارياً اتقرت من صفحته الرسمية
- [ ] سياسة خصوصية بتقول إن المحادثات بتتحفظ ولمدة قد إيه (`CONVERSATION_RETENTION_DAYS`)
