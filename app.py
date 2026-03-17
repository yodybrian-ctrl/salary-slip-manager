from flask import Flask, render_template, request, jsonify, send_file
import google.generativeai as genai
import json
import os
import uuid
from datetime import datetime
import subprocess
import io
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill
import csv
import tempfile
import PIL.Image

app = Flask(__name__)

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'records.json')


def load_records():
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_records(records):
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/models')
def list_models():
    api_key = request.args.get('api_key', '').strip()
    if not api_key:
        return jsonify({'error': 'api_keyパラメータが必要です'}), 400
    try:
        genai.configure(api_key=api_key)
        models = [
            {'name': m.name, 'display_name': m.display_name}
            for m in genai.list_models()
            if 'generateContent' in m.supported_generation_methods
        ]
        return jsonify({'models': models})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/parse', methods=['POST'])
def parse_pdf():
    try:
        return _parse_pdf_inner()
    except Exception as e:
        import traceback
        return jsonify({'error': f'サーバーエラー: {str(e)}', 'detail': traceback.format_exc()}), 500


def _parse_pdf_inner():
    api_key = request.form.get('api_key', '').strip()
    password = request.form.get('password', '').strip()
    pdf_file = request.files.get('pdf')

    if not pdf_file:
        return jsonify({'error': 'PDFファイルが必要です'}), 400
    if not api_key:
        return jsonify({'error': 'Gemini APIキーを入力してください'}), 400

    # pdftoppm の存在確認
    import shutil
    if not shutil.which('pdftoppm'):
        return jsonify({
            'error': 'pdftoppm が見つかりません。Homebrewで poppler をインストールしてください。\n'
                     '  brew install poppler'
        }), 500

    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, 'payslip.pdf')
        pdf_file.save(pdf_path)

        # Convert PDF to image
        img_prefix = os.path.join(tmpdir, 'page')
        cmd = ['pdftoppm', '-r', '200']
        if password:
            cmd.extend(['-upw', password])
        cmd.extend([pdf_path, img_prefix])

        result = subprocess.run(cmd, capture_output=True)
        if result.returncode != 0:
            err_msg = 'PDFの変換に失敗しました。'
            if password:
                err_msg += 'パスワードが正しいか確認してください。'
            return jsonify({'error': err_msg}), 400

        # Find generated PPM file
        ppm_files = sorted([
            f for f in os.listdir(tmpdir)
            if f.startswith('page') and f.endswith('.ppm')
        ])
        if not ppm_files:
            return jsonify({'error': '画像の生成に失敗しました'}), 500

        ppm_path = os.path.join(tmpdir, ppm_files[0])

        # PPM → PNG バイト列に変換（Gemini は PPM 非対応のため）
        img = PIL.Image.open(ppm_path)
        png_buf = io.BytesIO()
        img.save(png_buf, format='PNG')
        png_bytes = png_buf.getvalue()

        # Call Gemini Vision API
        try:
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel('gemini-3-flash-preview')

            prompt = """この給与明細の画像から情報を抽出し、以下のJSON形式のみで返してください（説明文不要）。

{
  "record_type": "給与" または "賞与"（明細の種類。タイトルや「賞与」「ボーナス」の記載があれば "賞与"、それ以外は "給与"）,
  "year": 年（数値）,
  "month": 月（数値）,
  "company": "会社名（不明なら空文字）",
  "income_items": [
    {"name": "項目名", "amount": 金額（整数・カンマなし）}
  ],
  "deduction_items": [
    {"name": "項目名", "amount": 金額（整数・カンマなし）}
  ],
  "total_income": 支給合計（整数）,
  "total_deduction": 控除合計（整数）,
  "net_income": 差引支給額（整数）
}

ルール：
- 金額が0や空欄の項目は除外
- ```json などのマークダウン記法は使わない
- JSONのみ返す"""

            image_part = {'mime_type': 'image/png', 'data': png_bytes}
            response = model.generate_content([prompt, image_part])
            result_text = response.text.strip()

            # Clean markdown if present
            if '```' in result_text:
                parts = result_text.split('```')
                for part in parts:
                    part = part.strip()
                    if part.startswith('json'):
                        part = part[4:].strip()
                    try:
                        parsed = json.loads(part)
                        return jsonify(parsed)
                    except Exception:
                        continue
                return jsonify({'error': 'AIの応答を解析できませんでした', 'raw': result_text}), 500

            parsed = json.loads(result_text)
            return jsonify(parsed)

        except json.JSONDecodeError as e:
            return jsonify({'error': f'JSON解析エラー: {str(e)}', 'raw': result_text}), 500
        except Exception as e:
            return jsonify({'error': f'Gemini APIエラー: {str(e)}'}), 500


@app.route('/api/records', methods=['GET'])
def get_records():
    return jsonify(load_records())


@app.route('/api/records', methods=['POST'])
def create_record():
    data = request.json
    records = load_records()

    new_type = data.get('record_type', '給与')
    for r in records:
        if (r['year'] == data['year']
                and r['month'] == data['month']
                and r.get('record_type', '給与') == new_type):
            return jsonify({
                'error': f"{data['year']}年{data['month']}月の{new_type}データは既に登録されています"
            }), 409

    data['id'] = str(uuid.uuid4())
    data['created_at'] = datetime.now().isoformat()
    records.append(data)
    records.sort(key=lambda x: (x['year'], x['month'], x.get('record_type', '給与')))
    save_records(records)
    return jsonify(data), 201


@app.route('/api/records/<record_id>', methods=['PUT'])
def update_record(record_id):
    data = request.json
    records = load_records()
    for i, r in enumerate(records):
        if r['id'] == record_id:
            data['id'] = record_id
            data['created_at'] = r.get('created_at', datetime.now().isoformat())
            data['updated_at'] = datetime.now().isoformat()
            records[i] = data
            records.sort(key=lambda x: (x['year'], x['month']))
            save_records(records)
            return jsonify(data)
    return jsonify({'error': 'レコードが見つかりません'}), 404


@app.route('/api/records/<record_id>', methods=['DELETE'])
def delete_record(record_id):
    records = load_records()
    records = [r for r in records if r['id'] != record_id]
    save_records(records)
    return jsonify({'success': True})


@app.route('/api/summary')
def get_summary():
    records = load_records()
    if not records:
        return jsonify({'years': [], 'records': []})

    years_data = {}
    for r in records:
        y = r['year']
        if y not in years_data:
            years_data[y] = []
        years_data[y].append(r)

    summary = []
    for year in sorted(years_data.keys()):
        yr = years_data[year]
        salary_records = [r for r in yr if r.get('record_type', '給与') == '給与']
        bonus_records  = [r for r in yr if r.get('record_type', '給与') == '賞与']

        total_income      = sum(r['total_income']     for r in yr)
        total_deduction   = sum(r['total_deduction']  for r in yr)
        net_income        = sum(r['net_income']        for r in yr)
        salary_income     = sum(r['total_income']     for r in salary_records)
        salary_net        = sum(r['net_income']        for r in salary_records)
        bonus_income      = sum(r['total_income']     for r in bonus_records)
        bonus_net         = sum(r['net_income']        for r in bonus_records)
        salary_months     = len(salary_records)

        entry = {
            'year': year,
            'total_income': total_income,
            'total_deduction': total_deduction,
            'net_income': net_income,
            'salary_income': salary_income,
            'salary_net': salary_net,
            'bonus_income': bonus_income,
            'bonus_net': bonus_net,
            'months': salary_months,
            'avg_monthly_income': salary_income // salary_months if salary_months else 0,
            'avg_monthly_net': salary_net // salary_months if salary_months else 0,
        }
        summary.append(entry)

    for i in range(1, len(summary)):
        prev = summary[i - 1]
        curr = summary[i]
        curr['yoy_income_diff'] = curr['total_income'] - prev['total_income']
        curr['yoy_net_diff'] = curr['net_income'] - prev['net_income']
        if prev['total_income'] > 0:
            curr['yoy_income_pct'] = round(
                (curr['total_income'] - prev['total_income']) / prev['total_income'] * 100, 1
            )
        if prev['net_income'] > 0:
            curr['yoy_net_pct'] = round(
                (curr['net_income'] - prev['net_income']) / prev['net_income'] * 100, 1
            )

    return jsonify({'years': summary, 'records': records})


@app.route('/api/export/excel')
def export_excel():
    records = load_records()
    if not records:
        return jsonify({'error': 'データがありません'}), 404

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = '給与明細一覧'

    all_income_names = []
    all_deduction_names = []
    for r in records:
        for item in r.get('income_items', []):
            if item['name'] not in all_income_names:
                all_income_names.append(item['name'])
        for item in r.get('deduction_items', []):
            if item['name'] not in all_deduction_names:
                all_deduction_names.append(item['name'])

    headers = (
        ['年', '月', '会社名']
        + all_income_names + ['支給合計']
        + all_deduction_names + ['控除合計', '差引支給額']
    )
    ws.append(headers)

    header_fill = PatternFill(start_color='1F4E79', end_color='1F4E79', fill_type='solid')
    for cell in ws[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')

    income_fill = PatternFill(start_color='E8F4FD', end_color='E8F4FD', fill_type='solid')
    deduction_fill = PatternFill(start_color='FEF3E2', end_color='FEF3E2', fill_type='solid')

    for r in records:
        income_map = {i['name']: i['amount'] for i in r.get('income_items', [])}
        deduction_map = {i['name']: i['amount'] for i in r.get('deduction_items', [])}
        row = [r['year'], r['month'], r.get('company', '')]
        row += [income_map.get(n, 0) for n in all_income_names]
        row.append(r['total_income'])
        row += [deduction_map.get(n, 0) for n in all_deduction_names]
        row.extend([r['total_deduction'], r['net_income']])
        ws.append(row)

    # Color coding for income / deduction columns
    income_start = 4
    income_end = 3 + len(all_income_names) + 1
    deduction_start = income_end + 1
    deduction_end = deduction_start + len(all_deduction_names)

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            col_idx = cell.column
            if income_start <= col_idx <= income_end:
                cell.fill = income_fill
            elif deduction_start <= col_idx <= deduction_end:
                cell.fill = deduction_fill
            if isinstance(cell.value, int):
                cell.number_format = '#,##0'

    for col in ws.columns:
        max_len = max((len(str(c.value)) if c.value is not None else 0) for c in col)
        ws.column_dimensions[col[0].column_letter].width = max(max_len + 2, 8)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name='給与明細.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )


@app.route('/api/export/csv')
def export_csv():
    records = load_records()
    if not records:
        return jsonify({'error': 'データがありません'}), 404

    all_income_names = []
    all_deduction_names = []
    for r in records:
        for item in r.get('income_items', []):
            if item['name'] not in all_income_names:
                all_income_names.append(item['name'])
        for item in r.get('deduction_items', []):
            if item['name'] not in all_deduction_names:
                all_deduction_names.append(item['name'])

    headers = (
        ['年', '月', '会社名']
        + all_income_names + ['支給合計']
        + all_deduction_names + ['控除合計', '差引支給額']
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)

    for r in records:
        income_map = {i['name']: i['amount'] for i in r.get('income_items', [])}
        deduction_map = {i['name']: i['amount'] for i in r.get('deduction_items', [])}
        row = [r['year'], r['month'], r.get('company', '')]
        row += [income_map.get(n, 0) for n in all_income_names]
        row.append(r['total_income'])
        row += [deduction_map.get(n, 0) for n in all_deduction_names]
        row.extend([r['total_deduction'], r['net_income']])
        writer.writerow(row)

    csv_bytes = output.getvalue().encode('utf-8-sig')
    return send_file(
        io.BytesIO(csv_bytes),
        as_attachment=True,
        download_name='給与明細.csv',
        mimetype='text/csv'
    )


if __name__ == '__main__':
    print('=' * 50)
    print('給与明細管理アプリを起動します')
    print('ブラウザで http://localhost:5000 を開いてください')
    print('=' * 50)
    app.run(debug=True, port=8080, use_reloader=False)
