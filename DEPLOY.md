# 無料で公開する手順(Streamlit Community Cloud + GitHub)

家族数人で、Macを使わずに使うための手順です。費用はかかりません。

## 仕組み
- アプリは Streamlit Community Cloud(無料)で動きます。
- 株価は、アプリの起動時と平日16:00(日本時間)以降の最初のアクセス時に、Yahoo Financeから自動で取得します。
  休止から復帰した直後の最初の人は、30〜60秒ほど待ちます。
- 観察銘柄は、GitHubの**非公開リポジトリ**に、ユーザーごとのファイル(`users/名前/watchlist.json`)として保存されます。
- 合言葉(`APP_PASSWORD`)を知っている人だけが入れます。ユーザー名は、入ったあとに入力します(登録は不要)。
- URLの末尾に `?u=名前` を付けてブックマークすると、次回からユーザー名の入力が不要です。
- 12時間アクセスが無いと、アプリは休止します。次に開いた人が「起こす」ボタンを押すと、復帰します。

## 手順

### 1. GitHubにコードを置く
1. GitHubのアカウントを作成します。
2. リポジトリを1つ作ります(例: `chart-app`)。コードにパスワードなどの秘密情報は含まれません。公開でも非公開でも構いません。
3. このフォルダで次を実行して、コードを送ります(`data/` と `.venv/` は `.gitignore` で除外済みです)。
   ```
   git init
   git add .
   git commit -m "first commit"
   git branch -M main
   git remote add origin https://github.com/<あなたのユーザー名>/chart-app.git
   git push -u origin main
   ```

### 2. 観察銘柄の保存用リポジトリを作る
1. GitHubで、**非公開(Private)**のリポジトリを作ります(例: `chart-data`)。「Add a README file」にチェックを入れて作成します。
2. 右上のアイコン → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token。
   - Repository access: Only select repositories → `chart-data` だけを選ぶ
   - Permissions: Repository permissions → **Contents: Read and write**
   - 作成後に表示されるトークン(`github_pat_...`)をコピーします。この画面を閉じると、もう一度見ることはできません。

### 3. Streamlit Community Cloudで公開する
1. https://share.streamlit.io に、GitHubアカウントでログインします。
2. Create app → 「Deploy a public app from GitHub」(非公開のコードの場合は、GitHubとの連携を許可します)。
   - Repository: `<ユーザー名>/chart-app`
   - Branch: `main`
   - Main file path: `app.py`
3. Advanced settings を開きます。
   - Python version: 3.12(または、選べる最新の安定版)
   - Secrets に、次を貼ります(値は自分のものに変えます)。
     ```toml
     APP_PASSWORD = "好きな合言葉"
     GITHUB_TOKEN = "github_pat_..."
     GITHUB_DATA_REPO = "<あなたのユーザー名>/chart-data"
     ```
4. Deploy を押します。表示されたURLを家族に共有し、合言葉は別の手段で伝えます。

## うまくいかないとき
- **「株価データを取得できませんでした」と出る**: Yahoo Financeに一時的に拒否されています。数分おいて、再読み込みしてください。
- **観察銘柄を保存できない**: トークンの権限(Contents: Read and write)と、`GITHUB_DATA_REPO` の綴りを確認してください。
- **合言葉を変えたい**: アプリの Settings → Secrets を書き換えます。

## 注意
- 株価の取得元(yfinance)は非公式です。家族での利用の範囲にとどめてください。
- 手元のMacでは、`APP_PASSWORD` を設定しなければ、これまでどおり合言葉なしで動きます。
