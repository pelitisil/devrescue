# Yeni GitHub reposuna yükleme

## Hazırlık

Git ve Python 3.12 kurulu olsun. ZIP'i açın; terminal `pyproject.toml` bulunan
`devrescue` klasöründe olsun. Önce README kurulum/denetim adımını çalıştırın.

GitHub'da kendi hesabınızda `devrescue` adlı **boş** bir repo açın. Görünürlüğü
ekiple belirleyin. Başlangıçta GitHub üzerinden ek README/.gitignore/lisans
oluşturmayın; bu dosyalar pakette zaten var. Diğer dört kişiyi collaborator
olarak ekleyin ve davetleri kabul ettiklerinden emin olun.

## İlk commit

```sh
git init -b main
git status --short --untracked-files=all
git add .
git status --short
git commit -m "chore: PRD 1.3 ekip başlangıç iskeleti"
```

Commit öncesi listede gerçek veri, model, `.venv` veya gizli dosya olmamalı.
Git isim/e-posta istiyorsa kendi Git kimliğinizi yerelde ayarlayın; arkadaşınızın
kimliğini kullanmayın.

GitHub'ın gösterdiği HTTPS adresiyle aşağıdaki **YERINE_KENDI_REPO_ADRESINIZI**
yer tutucusunu değiştirin; satırı bu hâliyle çalıştırmayın:

```sh
git remote add origin YERINE_KENDI_REPO_ADRESINIZI
git push -u origin main
```

Kimlik doğrulamasını kendi GitHub hesabınız/Git Credential Manager ile yapın.
Parola veya token repo dosyasına yazılmaz. Hiçbir repo bu paketle otomatik açılmadı.

## Diğer dört kişi

GitHub'daki **gerçek** repo adresini kopyalayıp clone eder; ZIP'ten ayrı bir
ikinci tarihçe başlatmaz. README kurulumu ardından kendi feature dalını açar.

## CODEOWNERS

`.github/CODEOWNERS.example` yalnız şablondur; şu an otomatik reviewer atamaz.
Gerçek GitHub kullanıcı adlarını ekleyip örnek uzantısını kaldırmadan etkin
olduğu söylenmez. Kişi adları GitHub login yerine geçmez.
CI ve branch protection bu pakette kurulu değildir; eklemek ayrıca ekip kararıdır.
