# GitHub çalışma başlangıcı

Repo hazır: https://github.com/pelitisil/devrescue (private).

Repo sahibi diğer dört kişiyi Settings → Collaborators üzerinden davet eder. Herkes kendi GitHub hesabını kullanır.

```sh
git clone https://github.com/pelitisil/devrescue.git
cd devrescue
git switch develop
git pull --ff-only origin develop
```

Kurulum README içindedir. Günlük push hedefi develop:

```sh
git pull --ff-only origin develop
git add <yalniz-ilgili-dosyalar>
git commit -m "feat: tamamlanan görevi açıkla"
git push origin develop
```

Aynı dosyada çalışmayı koordine edin. Force push kullanmayın. Büyük görevlerde develop tabanlı feature dalı ve develop hedefli PR kullanılabilir.

Hazır sürüm develop → main PR ile aktarılır. main için PR ve bir onay zorunluluğu, yönetici dahil bypass yasağı tanımlandı; force push ve silme izni verilmedi. Branch kilidi kullanılmadı; böylece onaylı PR birleştirilebilir. CI kurulmadı.

.github/CODEOWNERS.example yalnız örnektir; gerçek kullanıcı adları girilmeden etkin değildir.
