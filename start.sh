#!/bin/bash
# 給与明細管理アプリ 起動スクリプト

echo "=============================="
echo " 給与明細管理アプリ"
echo "=============================="

# 依存ライブラリのインストール確認
echo "依存ライブラリを確認中..."
pip install flask google-generativeai pillow openpyxl -q

echo ""
echo "サーバーを起動します..."
echo "ブラウザで http://localhost:8080 を開いてください"
echo "終了するには Ctrl+C を押してください"
echo ""

python app.py
