# SpamTitleBot — بوت رفع المقيّدين بلقب «محظور»

بوت تلجرام مكتوب بـ **Python (aiogram v3)** يتحقق من الحسابات المقيّدة عبر `@SpamBot` (عن طريق تحويل الرسالة والتحقق من مصدرها الرسمي وحداثتها)، ويرفع العضو بلقب **`محظور`** بأقل صلاحية شكلية فقط (`can_manage_chat=True`) مع مراقبة فورية ضد الفلود والروابط وتنزيل تلقائي عند المخالفة.

## 1. رفع المشروع إلى GitHub

ارفع محتويات هذا المجلد داخل مستودع (Repository) على حسابك في GitHub (من الأفضل أن يكون **Private** أو لا ترفع ملف `.env` أبداً — التوكن يُضاف فقط في إعدادات السيرفر).

```bash
git init
git add .
git commit -m "Initial commit: SpamTitleBot"
git branch -M main
git remote add origin https://github.com/USERNAME/REPO_NAME.git
git push -u origin main
```

## 2. ربط السيرفر بـ GitHub (نشر تلقائي مع كل Push)

### الخيار الأسهل: Render
1. ادخل إلى **Render** وسجّل الدخول بحساب GitHub.
2. اختر **New → Blueprint** واربط المستودع الذي رفعته (سيقرأ ملف `render.yaml` تلقائياً).
3. في خانة متغير البيئة `BOT_TOKEN`، الصق توكن البوت من `@BotFather`.
4. اضغط **Apply** — وأي تحديث ترفعه مستقبلاً على `main` في GitHub سيُحدّث السيرفر تلقائياً (`autoDeploy: true`).

> ملاحظة: على الخطة المجانية في Render يتم حفظ قاعدة البيانات في `/tmp/spam_title_bot.db` (مؤقتة عند إعادة تشغيل الحاوية). إذا أردت حفظاً دائماً 100% استخدم Persistent Disk أو Railway Volume على `/data`.

### الخيار البديل: Railway
1. اختر **New Project → Deploy from GitHub repo** وحدّد المستودع.
2. Railway سيتعرف على `Dockerfile` تلقائياً.
3. أضف المتغير `BOT_TOKEN` في تبويب **Variables** ثم اضغط **Deploy**.

### الخيار الثالث: VPS عبر Docker
```bash
git clone https://github.com/USERNAME/REPO_NAME.git
cd REPO_NAME
cp .env.example .env
# عدّل BOT_TOKEN داخل .env
docker build -t spam-title-bot .
docker run -d --restart unless-stopped --name spam-title-bot --env-file .env -v $(pwd)/data:/data spam-title-bot
```

## 3. إعداد البوت داخل المجموعة
1. أضف البوت إلى مجموعتك وارْفعه **مشرفاً (Admin)** بصلاحيات:
   - إضافة مشرفين جدد (`can_promote_members`)
   - حذف الرسائل (`can_delete_messages`)
   - تقييد/حظر الأعضاء (`can_restrict_members`)
2. اكتب `/setup` داخل المجموعة لنشر زر طلب لقب **`محظور`**.
