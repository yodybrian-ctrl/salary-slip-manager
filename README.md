# 給与明細管理アプリ (Salary Slip Manager)

PDFの給与明細をドラッグ＆ドロップするだけで登録・管理できるローカルWebアプリです。Gemini Vision APIを使用して、複数フォーマットの給与明細を自動解析します。

## 機能

- **PDFの自動解析**: Gemini Vision APIによる複数フォーマット対応（パスワード付きPDFも対応）
- **一括アップロード**: 複数PDFをまとめてドラッグ＆ドロップ
- **賞与対応**: 月給と賞与を別々に管理・集計
- **年収計算**: 支給合計・手取り合計の年次集計
- **前年比較**: 年度ごとの給与増減を表示
- **月別グラフ**: 給与・手取り・賞与の推移をグラフ表示
- **内訳表示**: グラフのバーをクリックすると支給・控除の内訳を円グラフで表示
- **エクスポート**: Excel / CSV形式でデータ出力
- **ローカル動作**: データはすべてローカルのJSONファイルに保存

## 動作環境

- Python 3.8以上
- [Gemini API キー](https://aistudio.google.com/app/apikey)（無料で取得可能）
- poppler-utils（PDF変換用）

## セットアップ

### 1. poppler-utils のインストール

**macOS:**
```bash
brew install poppler
```

**Ubuntu / Debian:**
```bash
sudo apt-get install poppler-utils
```

**Windows:**
[Releases · oschwartz10612/poppler-windows](https://github.com/oschwartz10612/poppler-windows/releases) からダウンロードし、`pdftoppm` をPATHに追加してください。

### 2. リポジトリのクローン

```bash
git clone https://github.com/YOUR_USERNAME/salary-slip-manager.git
cd salary-slip-manager
```

### 3. アプリの起動

```bash
bash start.sh
```

依存パッケージが自動インストールされ、ブラウザで `http://localhost:8080` を開いてください。

## 使い方

1. **APIキーの設定**: 画面右上の「APIキー設定」にGemini APIキーを入力
2. **給与明細の登録**: 「明細を登録」タブにPDFをドラッグ＆ドロップ（複数可）
3. **パスワードの入力**: パスワード付きPDFの場合は入力欄に入力
4. **解析と保存**: 「AIで解析」ボタンをクリック → 内容確認 → 「保存」
5. **ダッシュボード**: 年収サマリーやグラフを確認

## セキュリティに関する注意

- このアプリは**ローカル専用**として設計されています
- 公開サーバーへのデプロイは想定していません（認証機能なし）
- APIキーはブラウザのlocalStorageに保存されます。共有PCでの使用は避けてください
- 給与データは `data/records.json` にローカル保存されます（`.gitignore` で除外済み）

## 技術スタック

- **Backend**: Python / Flask
- **AI解析**: Google Gemini Vision API
- **PDF処理**: pdftoppm (poppler) + Pillow
- **Frontend**: HTML / CSS / JavaScript / Chart.js
- **データ保存**: JSON（ローカルファイル）
- **エクスポート**: openpyxl (Excel)

## ライセンス

MIT
