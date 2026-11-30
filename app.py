import os, sqlite3, secrets, time
from functools import wraps
from flask import Flask, request, redirect, session, render_template_string, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))
DB = os.environ.get("DATABASE_PATH", "platform.db")

def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS teacher(
            id INTEGER PRIMARY KEY, password TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS students(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL,
            guardian TEXT NOT NULL, code TEXT UNIQUE, approved INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS exams(
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT,
            duration INTEGER DEFAULT 0, published INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS questions(
            id INTEGER PRIMARY KEY, exam_id INTEGER, body TEXT, kind TEXT,
            a TEXT, b TEXT, c TEXT, d TEXT, answer TEXT, points REAL);
        CREATE TABLE IF NOT EXISTS attempts(
            id INTEGER PRIMARY KEY, student_id INTEGER, exam_id INTEGER,
            started REAL, submitted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS responses(
            id INTEGER PRIMARY KEY, attempt_id INTEGER, question_id INTEGER,
            answer TEXT, score REAL DEFAULT 0, graded INTEGER DEFAULT 0);
        """)
        if not c.execute("SELECT id FROM teacher").fetchone():
            c.execute("INSERT INTO teacher(password) VALUES(?)",
                (generate_password_hash(os.environ.get("TEACHER_PASSWORD",
                                                       secrets.token_urlsafe(16))),))

init()

def teacher_only(f):
    @wraps(f)
    def w(*a, **k):
        if session.get("role") != "teacher":
            return redirect("/teacher_login")
        return f(*a, **k)
    return w

def student_only(f):
    @wraps(f)
    def w(*a, **k):
        if session.get("role") != "student":
            return redirect("/student_login")
        return f(*a, **k)
    return w

def page(title, body):
    return render_template_string("""
    <!doctype html><html lang="ar" dir="rtl">
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{{title}}</title>
    <style>
    body{font-family:Tahoma;background:#f1f4f9;color:#172554;margin:0}
    main{max-width:900px;margin:20px auto;padding:15px}
    section{background:white;padding:20px;margin:15px 0;border-radius:12px}
    input,textarea,select{width:100%;padding:12px;margin:8px 0;
    box-sizing:border-box;border:1px solid #ccd3df;border-radius:8px}
    button,.btn{background:#234eb5;color:white;padding:12px;
    border:0;border-radius:8px;display:inline-block;text-decoration:none;margin:5px}
    .danger{background:#b42318}.muted{color:#64748b}
    </style><main><h1>منصة مس ندا عاطف</h1>
    <section>{{body|safe}}</section></main>
    """,title=title,body=body)

@app.route("/")
def home():
    return page("الرئيسية", """
    <h2>منصة مس ندا عاطف</h2>
    <a class='btn' href='/register'>تسجيل طالب</a>
    <a class='btn' href='/student_login'>دخول الطالب</a>
    <a class='btn' href='/teacher_login'>دخول المعلمة</a>
    <a class='btn' href='/display'>شاشة الترتيب</a>
    """)

@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        name=request.form.get("name","").strip()
        phone=request.form.get("phone","").strip()
        guardian=request.form.get("guardian","").strip()
        if len(name.split())<3 or not phone or not guardian:
            return page("التسجيل","الاسم الثلاثي ورقما الهاتف مطلوبان.")
        with conn() as c:
            c.execute("INSERT INTO students(name,phone,guardian) VALUES(?,?,?)",
                      (name,phone,guardian))
        return page("التسجيل","تم إرسال الطلب. انتظر موافقة المعلمة.")
    return page("التسجيل", """
    <form method='post'>
    <input name='name' placeholder='الاسم الثلاثي' required>
    <input name='phone' placeholder='رقم هاتف الطالب' required>
    <input name='guardian' placeholder='رقم ولي الأمر' required>
    <button>إرسال الطلب</button></form>
    """)

@app.route("/teacher_login",methods=["GET","POST"])
def teacher_login():
    if request.method=="POST":
        with conn() as c:
            t=c.execute("SELECT * FROM teacher LIMIT 1").fetchone()
        if t and check_password_hash(t["password"],request.form.get("password","")):
            session.clear()
            session["role"]="teacher"
            return redirect("/dashboard")
        return page("دخول المعلمة","كلمة المرور غير صحيحة.")
    return page("دخول المعلمة", """
    <form method='post'>
    <input name='password' type='password' placeholder='كلمة المرور' required>
    <button>دخول</button></form>
    """)

@app.route("/student_login",methods=["GET","POST"])
def student_login():
    if request.method=="POST":
        code=request.form.get("code","").strip().upper()
        with conn() as c:
            s=c.execute("SELECT * FROM students WHERE code=? AND approved=1",
                        (code,)).fetchone()
        if s:
            session.clear()
            session["role"]="student"
            session["sid"]=s["id"]
            return redirect("/student")
        return page("دخول الطالب","الكود غير صحيح أو لم تتم الموافقة.")
    return page("دخول الطالب", """
    <form method='post'>
    <input name='code' placeholder='كود الطالب' required>
    <button>دخول</button></form>
    """)

@app.route("/dashboard")
@teacher_only
def dashboard():
    with conn() as c:
        pending=c.execute("SELECT * FROM students WHERE approved=0").fetchall()
        exams=c.execute("SELECT * FROM exams ORDER BY id DESC").fetchall()
        students=c.execute("SELECT * FROM students ORDER BY id DESC").fetchall()
        attempts=c.execute("""
        SELECT a.id,s.name,e.title FROM attempts a
        JOIN students s ON s.id=a.student_id
        JOIN exams e ON e.id=a.exam_id WHERE a.submitted=1
        """).fetchall()
    body="<h2>لوحة المعلمة</h2>"
    body+="<a class='btn' href='/new_exam'>إنشاء امتحان</a>"
    body+="<a class='btn' href='/leaderboard'>الترتيب</a>"
    body+="<a class='btn' href='/change_password'>تغيير كلمة المرور</a>"
    body+="<h3>طلبات التسجيل</h3>"
    for s in pending:
        body+=f"""<section>{s['name']}<br>
        <a class='btn' href='/approve/{s['id']}'>موافقة</a>
        <a class='btn danger' href='/reject/{s['id']}'>رفض</a></section>"""
    body+="<h3>الطلاب المقبولون</h3>"
    for s in students:
        if s["approved"]:
            body+=f"<p>{s['name']}</p>"
    body+="<h3>الامتحانات</h3>"
    for e in exams:
        body+=f"""<section>{e['title']} —
        {'منشور' if e['published'] else 'غير منشور'}
        <a class='btn' href='/edit_exam/{e['id']}'>إدارة الأسئلة</a>
        <a class='btn' href='/publish/{e['id']}'>تبديل النشر</a></section>"""
    body+="<h3>التصحيح</h3>"
    for a in attempts:
        body+=f"<p>{a['name']} — {a['title']} <a href='/grade/{a['id']}'>تصحيح</a></p>"
    body+="<a href='/logout'>خروج</a>"
    return page("لوحة المعلمة",body)

@app.route("/approve/<int:sid>")
@teacher_only
def approve(sid):
    code=secrets.token_hex(4).upper()
    with conn() as c:
        c.execute("UPDATE students SET approved=1,code=? WHERE id=?",(code,sid))
    return page("موافقة",f"كود الطالب: <b>{code}</b><br><a href='/dashboard'>عودة</a>")

@app.route("/reject/<int:sid>")
@teacher_only
def reject(sid):
    with conn() as c:
        c.execute("DELETE FROM students WHERE id=? AND approved=0",(sid,))
    return redirect("/dashboard")

@app.route("/new_exam",methods=["GET","POST"])
@teacher_only
def new_exam():
    if request.method=="POST":
        with conn() as c:
            cur=c.execute("INSERT INTO exams(title,description,duration) VALUES(?,?,?)",
                (request.form.get("title"),request.form.get("description"),
                 int(request.form.get("duration") or 0)))
        return redirect("/edit_exam/"+str(cur.lastrowid))
    return page("إنشاء امتحان", """
    <form method='post'>
    <input name='title' placeholder='عنوان الامتحان' required>
    <textarea name='description' placeholder='وصف'></textarea>
    <input name='duration' type='number' min='0' placeholder='المدة بالدقائق'>
    <button>إنشاء</button></form>
    """)

@app.route("/edit_exam/<int:eid>",methods=["GET","POST"])
@teacher_only
def edit_exam(eid):
    with conn() as c:
        exam=c.execute("SELECT * FROM exams WHERE id=?",(eid,)).fetchone()
        if not exam: return page("خطأ","الامتحان غير موجود.")
        if request.method=="POST":
            kind=request.form.get("kind","mcq")
            c.execute("""INSERT INTO questions
            (exam_id,body,kind,a,b,c,d,answer,points)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (eid,request.form.get("body"),kind,
             request.form.get("a"),request.form.get("b"),
             request.form.get("c"),request.form.get("d"),
             request.form.get("answer","").strip().lower(),
             float(request.form.get("points") or 1)))
        qs=c.execute("SELECT * FROM questions WHERE exam_id=?",(eid,)).fetchall()
    body="<h2>"+exam["title"]+"</h2>"
    body+="""<form method='post'><textarea name='body' placeholder='السؤال' required></textarea>
    <select name='kind'><option value='mcq'>اختيار من متعدد</option>
    <option value='essay'>مقالي</option></select>"""
    for x in ["a","b","c","d"]:
        body+=f"<input name='{x}' placeholder='الاختيار {x.upper()} (للاختياري)'>"
    body+="<input name='answer' placeholder='الإجابة الصحيحة (a,b,c,d) للاختياري'>"
    body+="<input name='points' type='number' min='0' step='0.5' value='1'>"
    body+="<button>إضافة سؤال</button></form><h3>الأسئلة</h3>"
    for q in qs:
        body+=f"<p>{q['body']} — {q['kind']} — {q['points']}</p>"
    body+="<a class='btn' href='/dashboard'>عودة</a>"
    return page("إدارة الامتحان",body)

@app.route("/publish/<int:eid>")
@teacher_only
def publish(eid):
    with conn() as c:
        c.execute("UPDATE exams SET published=1-published WHERE id=?",(eid,))
    return redirect("/dashboard")

@app.route("/student")
@student_only
def student_home():
    with conn() as c:
        exams=c.execute("SELECT * FROM exams WHERE published=1").fetchall()
        attempts=c.execute("SELECT * FROM attempts WHERE student_id=?",
                          (session["sid"],)).fetchall()
    submitted=[a["exam_id"] for a in attempts if a["submitted"]]
    body="<h2>الامتحانات</h2>"
    for e in exams:
        if e["id"] not in submitted:
            body+=f"<p>{e['title']} <a class='btn' href='/take/{e['id']}'>ابدأ</a></p>"
        else:
            body+=f"<p>{e['title']} — تم التسليم</p>"
    body+="<a href='/logout'>خروج</a>"
    return page("الطالب",body)

@app.route("/take/<int:eid>",methods=["GET","POST"])
@student_only
def take(eid):
    with conn() as c:
        exam=c.execute("SELECT * FROM exams WHERE id=? AND published=1",
                       (eid,)).fetchone()
        qs=c.execute("SELECT * FROM questions WHERE exam_id=?",(eid,)).fetchall()
        old=c.execute("SELECT * FROM attempts WHERE student_id=? AND exam_id=?",
                      (session["sid"],eid)).fetchone()
        if not exam: return page("خطأ","الامتحان غير متاح.")
        if old and old["submitted"]: return page("الامتحان","تم التسليم سابقًا.")
        if not old:
            cur=c.execute("INSERT INTO attempts(student_id,exam_id,started) VALUES(?,?,?)",
                          (session["sid"],eid,time.time()))
            aid=cur.lastrowid
        else:
            aid=old["id"]
        deadline=exam["duration"]*60
        remaining=deadline-(time.time()-old["started"]) if old and deadline else deadline
        if request.method=="POST":
            if deadline and remaining<=0:
                c.execute("UPDATE attempts SET submitted=1 WHERE id=?",(aid,))
                return page("الامتحان","انتهى الوقت.")
            total=0
            for q in qs:
                ans=request.form.get(str(q["id"]),"").strip().lower()
                mark=q["points"] if q["kind"]=="mcq" and ans==q["answer"] else 0
                total+=mark
                c.execute("INSERT INTO responses(attempt_id,question_id,answer,score,graded) VALUES(?,?,?,?,?)",
                    (aid,q["id"],ans,mark,1 if q["kind"]=="mcq" else 0))
            c.execute("UPDATE attempts SET submitted=1 WHERE id=?",(aid,))
            return page("التسليم","تم تسليم الامتحان.")
    body=f"<h2>{exam['title']}</h2><p>{exam['description'] or ''}</p>"
    if exam["duration"]:
        body+=f"<p>المدة: {exam['duration']} دقيقة</p>"
    body+="<form method='post'>"
    for q in qs:
        body+=f"<fieldset><p>{q['body']} ({q['points']})</p>"
        if q["kind"]=="mcq":
            for key in ["a","b","c","d"]:
                if q[key]:
                    body+=f"<label><input type='radio' name='{q['id']}' value='{key}' required> {q[key]}</label><br>"
        else:
            body+=f"<textarea name='{q['id']}' placeholder='الإجابة'></textarea>"
        body+="</fieldset>"
    body+="<button>تسليم الامتحان</button></form>"
    return page("الامتحان",body)

@app.route("/grade/<int:aid>",methods=["GET","POST"])
@teacher_only
def grade(aid):
    with conn() as c:
        rows=c.execute("""SELECT r.*,q.body,q.kind,q.points
        FROM responses r JOIN questions q ON q.id=r.question_id
        WHERE r.attempt_id=?""",(aid,)).fetchall()
        if request.method=="POST":
            for r in rows:
                mark=float(request.form.get(str(r["id"]),r["score"]) or 0)
                mark=max(0,min(mark,r["points"]))
                c.execute("UPDATE responses SET score=?,graded=1 WHERE id=?",
                          (mark,r["id"]))
            return redirect("/dashboard")
    body="<form method='post'>"
    for r in rows:
        body+=f"<p>{r['body']}<br>إجابة الطالب: {r['answer']}</p>"
        if r["kind"]=="essay":
            body+=f"<input name='{r['id']}' type='number' min='0' max='{r['points']}' value='{r['score']}'>"
        else:
            body+=f"<p>درجة الاختياري: {r['score']}</p>"
    body+="<button>حفظ التصحيح</button></form>"
    return page("التصحيح",body)

@app.route("/leaderboard")
@teacher_only
def leaderboard():
    with conn() as c:
        rows=c.execute("""SELECT s.name,SUM(r.score) total
        FROM students s LEFT JOIN attempts a ON a.student_id=s.id
        LEFT JOIN responses r ON r.attempt_id=a.id
        WHERE s.approved=1 AND a.submitted=1
        GROUP BY s.id ORDER BY total DESC""").fetchall()
    body="<h2>ترتيب الطلاب</h2>"
    for i,r in enumerate(rows,1):
        body+=f"<p>{i} — {r['name']} — {r['total'] or 0}</p>"
    return page("الترتيب",body)

@app.route("/display")
def display():
    with conn() as c:
        rows=c.execute("""SELECT s.name,SUM(r.score) total
        FROM students s LEFT JOIN attempts a ON a.student_id=s.id
        LEFT JOIN responses r ON r.attempt_id=a.id
        WHERE s.approved=1 AND a.submitted=1
        GROUP BY s.id ORDER BY total DESC""").fetchall()
    body="<h2>ترتيب الطلاب</h2>"
    for i,r in enumerate(rows,1):
        body+=f"<p>{i} — {r['name']} — {r['total'] or 0}</p>"
    return page("شاشة الترتيب",body)

@app.route("/change_password",methods=["GET","POST"])
@teacher_only
def change_password():
    if request.method=="POST":
        old=request.form.get("old","")
        new=request.form.get("new","")
        with conn() as c:
            t=c.execute("SELECT * FROM teacher LIMIT 1").fetchone()
            if not check_password_hash(t["password"],old):
                return page("تغيير كلمة المرور","كلمة المرور الحالية غير صحيحة.")
            if len(new)<12:
                return page("تغيير كلمة المرور","كلمة المرور الجديدة 12 حرفًا على الأقل.")
            c.execute("UPDATE teacher SET password=? WHERE id=?",
                      (generate_password_hash(new),t["id"]))
        return page("تغيير كلمة المرور","تم التغيير.")
    return page("تغيير كلمة المرور", """
    <form method='post'><input name='old' type='password' placeholder='الحالية' required>
    <input name='new' type='password' minlength='12' placeholder='الجديدة' required>
    <button>حفظ</button></form>
    """)

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
