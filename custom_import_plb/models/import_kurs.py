from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import requests
import http.client
import json
from bs4 import BeautifulSoup
import re
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)

class ImportKursKemenkeu(models.Model):
    _name = 'import.kurs.kemenkeu'
    _description = 'Master Kurs Pajak (Kemenkeu)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'start_date desc, id desc'

    name = fields.Char('Nomor SK / Referensi', required=True, default='Draft', tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed (Locked)')
    ], string='Status', default='draft', tracking=True)

    # --- PERIODE BERLAKU ---
    start_date = fields.Date('Tanggal Mulai (Rabu)', required=True, tracking=True, default=fields.Date.today)
    end_date = fields.Date('Tanggal Selesai (Selasa)', required=True, tracking=True, default=lambda self: fields.Date.today() + timedelta(days=6))

    # --- BUKTI OTENTIK ---
    evidence_file = fields.Binary('File Bukti (PDF/Img)', attachment=True, help="Upload Screenshot Web Kemenkeu atau PDF KMK")
    evidence_name = fields.Char('Nama File')
    is_verified = fields.Boolean('Saya menyatakan data sudah diverifikasi sesuai web resmi Kemenkeu', default=False, tracking=True)
    
    source_url = fields.Char('URL Sumber', default='https://fiskal.kemenkeu.go.id/informasi-publik/kurs-pajak')
    confirmed_uid = fields.Many2one('res.users', 'Dikonfirmasi Oleh', readonly=True)
    confirmed_date = fields.Datetime('Waktu Konfirmasi', readonly=True)

    # --- [NEW] PENANDA SUMBER DATA ---
    is_api_sourced = fields.Boolean('Sumber dari API', default=False, readonly=True, 
                                    help="Otomatis True jika data diambil sukses via API CEISA.")

    # --- KONFIGURASI API CEISA (The Credential Vault) ---
    # Default "123" agar tidak error saat install, tapi user tahu ini dummy.
    api_host = fields.Char('API Host', default='apis-gw.beacukai.go.id', required=True)
    api_origin = fields.Char('Origin', default='123')
    api_platform_id = fields.Char('Platform ID', default='123')
    api_key = fields.Char('Beacukai-Api-Key', default='123')
    
    api_username = fields.Char('Username Portal', default='123')
    api_password = fields.Char('Password Portal', default='123')
    api_cookie = fields.Char('Cookie (Static)', default='123')

    # --- KONFIGURASI SCRAPING (Plan B) ---
    scrape_index_code = fields.Integer('Posisi Kolom Kode', default=1, help="Urutan kolom Kode Mata Uang di website")
    scrape_index_rate = fields.Integer('Posisi Kolom Nilai', default=2, help="Urutan kolom Nilai Rupiah di website")
    
    # --- DETAIL KURS ---
    line_ids = fields.One2many('import.kurs.kemenkeu.line', 'header_id', string='Detail Kurs')

    # =========================================================
    #  MAIN BUTTON: HYBRID FETCHER
    # =========================================================
    def action_get_kurs_hybrid(self):
        """
        Logika Hybrid:
        1. Coba API CEISA (Plan A).
        2. Jika Gagal, Coba Scraping Web (Plan B).
        3. Tampilkan Notifikasi Hasil (Sticky).
        """
        self.ensure_one()
        summary_report = ""
        source_used = ""
        success_count = 0
        
        # --- PLAN A: API CEISA ---
        _logger.info("HYBRID FETCHER: Mencoba Plan A (API Ceisa)...")
        api_success, api_data, api_msg = self._fetch_api_ceisa()
        
        if api_success:
            source_used = "API CEISA (Live)"
            self._upsert_lines(api_data)
            success_count = len(api_data)
            
            # [NEW] OTOMATISASI HEADER JIKA API SUKSES
            self.write({
                'is_api_sourced': True,
                'name': f"CEISA/{fields.Date.today().strftime('%Y-%m-%d')}", # Otomatis Nomor Referensi
                'is_verified': True # Auto Verified karena System-to-System
            })

            # Buat Report
            for item in api_data:
                summary_report += f"✅ {item['code']} : {item['rate']:,.2f}\n"
                
            return self._show_sticky_notification(
                title=f"Sukses Update ({source_used})",
                message=f"Berhasil menarik {success_count} mata uang.\nNomor Referensi otomatis terisi.\n\n{summary_report}",
                type='success'
            )

        # --- PLAN B: WEBSITE SCRAPING (FALLBACK) ---
        _logger.warning(f"HYBRID FETCHER: Plan A Gagal ({api_msg}). Beralih ke Plan B (Scraping)...")
        scrape_success, scrape_data, scrape_msg = self._fetch_website_scraping()
        
        if scrape_success:
            source_used = "Website Kemenkeu (Backup)"
            self._upsert_lines(scrape_data)
            success_count = len(scrape_data)
            
            # [NEW] RESET PENANDA JIKA PAKE SCRAPING (Manual Validation)
            self.write({
                'is_api_sourced': False,
                # Name tidak diubah, biarkan user input SK Manual
                'is_verified': False
            })
            
            for item in scrape_data:
                summary_report += f"⚠️ {item['code']} : {item['rate']:,.2f}\n"
                
            return self._show_sticky_notification(
                title=f"Update Berhasil via BACKUP",
                message=f"Koneksi API Gagal. Data diambil dari Website.\nMohon input Nomor SK dan Upload Bukti secara manual.\n\n{summary_report}",
                type='warning'
            )

        # --- PLAN C: GAGAL TOTAL ---
        _logger.error("HYBRID FETCHER: Semua metode gagal.")
        raise UserError(f"GAGAL UPDATE KURS!\n\n"
                        f"1. API Ceisa: {api_msg}\n"
                        f"2. Website Scraper: {scrape_msg}\n\n"
                        f"Mohon input manual atau periksa koneksi internet & kredensial.")

    # =========================================================
    #  PLAN A: API CEISA (Logic Low-Level)
    # =========================================================
    def _fetch_api_ceisa(self):
        """ Return: (Boolean Success, List Data, String Message) """
        try:
            # 1. Get Token
            token = self._get_ceisa_token()
            if not token:
                return False, [], "Gagal mendapatkan Token (Cek Username/Password)."

            # 2. Prepare Connection
            conn = http.client.HTTPSConnection(self.api_host, timeout=10)
            headers = {
                'Host': self.api_host,
                'Content-Type': 'application/json',
                'Origin': self.api_origin,
                'id_platform': self.api_platform_id,
                'Beacukai-Api-Key': self.api_key,
                'Authorization': 'Bearer ' + token,
                'Cookie': self.api_cookie
            }

            # 3. Loop Active Currencies
            active_currencies = self.env['import.reference'].search([('category', '=', 'valuta')])
            fetched_data = []
            
            for curr in active_currencies:
                try:
                    # Endpoint dinamis sesuai mata uang
                    endpoint = f"/openapi/kurs/{curr.code}" 
                    conn.request("GET", endpoint, '', headers)
                    res = conn.getresponse()
                    
                    if res.status == 200:
                        data_raw = res.read().decode("utf-8")
                        result = json.loads(data_raw)
                        
                        # Parsing sesuai struktur response snippet user
                        # Asumsi: result['data'][0]['nilaiKurs']
                        if 'data' in result and len(result['data']) > 0:
                            nilai_kurs = float(result['data'][0].get('nilaiKurs', 0))
                            if nilai_kurs > 0:
                                fetched_data.append({
                                    'valuta_id': curr.id,
                                    'code': curr.code,
                                    'rate': nilai_kurs,
                                    'source': 'API'
                                })
                except Exception as e_curr:
                    _logger.info(f"API Skip {curr.code}: {str(e_curr)}")
                    continue # Lanjut ke mata uang berikutnya

            if not fetched_data:
                return False, [], "Token OK, tapi tidak ada data kurs yang terbaca."
                
            return True, fetched_data, "OK"

        except Exception as e:
            return False, [], str(e)

    def _get_ceisa_token(self):
        try:
            conn = http.client.HTTPSConnection(self.api_host, timeout=10)
            payload = json.dumps({
                "username": self.api_username,
                "password": self.api_password
            })
            headers = {
                'Content-Type': 'application/json',
                'Cookie': self.api_cookie
            }
            conn.request("POST", "/nle-oauth/v1/user/login", payload, headers)
            res = conn.getresponse()
            
            if res.status != 200:
                _logger.warning(f"API Token Failed: Status {res.status}")
                return False

            data_raw = res.read().decode("utf-8")
            data = json.loads(data_raw)
            
            # Parsing Token
            return data.get('item', {}).get('access_token')
            
        except Exception as e:
            _logger.error(f"API Token Error: {str(e)}")
            return False

    # =========================================================
    #  PLAN B: WEBSITE SCRAPING (Refactored)
    # =========================================================
    def _fetch_website_scraping(self):
        """ Return: (Boolean Success, List Data, String Message) """
        try:
            url = self.source_url
            headers = {'User-Agent': 'Mozilla/5.0'}
            response = requests.get(url, headers=headers, timeout=15)
            
            if response.status_code != 200:
                return False, [], f"HTTP Error {response.status_code}"

            soup = BeautifulSoup(response.content, 'html.parser')
            tables = soup.find_all('table')
            if not tables:
                return False, [], "Tabel HTML tidak ditemukan."
            
            target_table = tables[0]
            rows = target_table.find_all('tr')
            idx_code = self.scrape_index_code
            idx_rate = self.scrape_index_rate
            
            fetched_data = []
            
            for row in rows:
                cols = row.find_all('td')
                if len(cols) > max(idx_code, idx_rate):
                    raw_text = cols[idx_code].text.strip()
                    rate_text = cols[idx_rate].text.strip()
                    
                    if "Mata Uang" in raw_text: continue

                    # Logic Pencarian Cerdas (Alias & Regex)
                    valuta = self.env['import.reference'].search([
                        ('category', '=', 'valuta'),
                        ('kemenkeu_alias', '=', raw_text)
                    ], limit=1)
                    
                    if not valuta:
                        match = re.search(r'\((.*?)\)', raw_text)
                        if match:
                            code_str = match.group(1).strip().upper()
                            if len(code_str) == 3:
                                valuta = self.env['import.reference'].search([
                                    ('category', '=', 'valuta'),
                                    ('code', '=', code_str)
                                ], limit=1)
                                if valuta:
                                    # Auto-Learning Alias
                                    valuta.sudo().write({'kemenkeu_alias': raw_text})

                    if valuta:
                        try:
                            rate_clean = rate_text.replace('.', '').replace(',', '.')
                            rate_float = float(rate_clean)
                            fetched_data.append({
                                'valuta_id': valuta.id,
                                'code': valuta.code,
                                'rate': rate_float,
                                'source': 'WEB'
                            })
                        except:
                            continue
            
            if not fetched_data:
                return False, [], "Scraping jalan tapi data kosong."
                
            return True, fetched_data, "OK"

        except Exception as e:
            return False, [], str(e)

    # =========================================================
    #  LOGIC UPSERT (UPDATE IF EXISTS, INSERT IF NOT)
    # =========================================================
    def _upsert_lines(self, data_list):
        """ 
        Mencegah duplikasi baris untuk mata uang yang sama di header ini.
        """
        for item in data_list:
            # 1. Cari apakah baris ini sudah ada?
            existing_line = self.line_ids.filtered(lambda l: l.valuta_id.id == item['valuta_id'])
            
            if existing_line:
                # UPDATE (Overwrite nilai lama)
                existing_line.write({'rate': item['rate']})
            else:
                # CREATE (Baris baru)
                self.write({
                    'line_ids': [(0, 0, {
                        'valuta_id': item['valuta_id'],
                        'rate': item['rate']
                    })]
                })

    # =========================================================
    #  UX HELPER: STICKY NOTIFICATION
    # =========================================================
    def _show_sticky_notification(self, title, message, type='success'):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': type,
                'sticky': True,  # PENTING: Agar tidak hilang otomatis
                'next': {'type': 'ir.actions.client', 'tag': 'reload'}
            }
        }

    # =========================================================
    #  ACTION: LOCK & CONFIRM (UPDATED LOGIC)
    # =========================================================
    def action_confirm(self):
        self.ensure_one()
        errors = []
        
        # [NEW] LOGIC BYPASS VALIDASI
        # Jika dari API -> Skip Validasi Bukti Fisik
        # Jika Manual/Scraping -> Wajib Validasi
        
        if not self.is_api_sourced:
            if not self.is_verified: 
                errors.append("- Anda BELUM mencentang pernyataan verifikasi.")
            if not self.evidence_file: 
                errors.append("- Bukti Fisik (Screenshot/PDF) BELUM diupload.")
        
        # Cek Data Kosong (Berlaku untuk semua)
        if not self.line_ids: 
            errors.append("- Tabel Kurs masih kosong.")
        
        if errors: 
            raise ValidationError("GAGAL KONFIRMASI!\n" + "\n".join(errors))
        
        self.write({
            'state': 'confirmed',
            'confirmed_uid': self.env.user.id,
            'confirmed_date': fields.Datetime.now()
        })

    # =========================================================
    #  HELPER METHOD: DIPANGGIL DARI JOB / INVOICE / LS
    # =========================================================
    @api.model
    def get_or_create_automatic(self, target_date, valuta_id):
        """
        Fungsi Cerdas:
        1. Cek apakah Kurs Tanggal tersebut sudah ada (Confirmed)?
        2. Jika belum, hitung periode (Rabu-Selasa), Create Baru, Fetch API, lalu Confirm.
        3. Return nilai kurs ke pemanggil.
        """
        if not target_date or not valuta_id:
            return {'status': 'error', 'msg': 'Tanggal atau Mata Uang belum diisi.'}

        # A. Cek Existing Data (Priority)
        existing = self.search([
            ('state', '=', 'confirmed'),
            ('start_date', '<=', target_date),
            ('end_date', '>=', target_date),
            ('line_ids.valuta_id', '=', valuta_id)
        ], limit=1, order='id desc')

        if existing:
            line = existing.line_ids.filtered(lambda l: l.valuta_id.id == valuta_id)
            return {
                'status': 'found',
                'rate': line.rate,
                'source': existing.name
            }

        # B. Jika Belum Ada: Buat Baru
        # Hitung Mundur ke hari Rabu terakhir
        target_dt = fields.Date.from_string(target_date)
        weekday = target_dt.weekday() # 0=Senin, 2=Rabu
        days_to_subtract = (weekday - 2) % 7
        start_date = target_dt - timedelta(days=days_to_subtract)
        end_date = start_date + timedelta(days=6)

        # C. Create Header Draft
        new_kurs = self.create({
            'start_date': start_date,
            'end_date': end_date,
            'name': 'Draft Auto-System',
            'is_verified': True # Auto-verify karena by system
        })

        # D. Jalankan Hybrid Fetcher (API -> Scraping)
        # Kita panggil method internalnya langsung
        api_success, api_data, api_msg = new_kurs._fetch_api_ceisa()
        
        fetched_data = []
        source_name = ""
        
        if api_success:
            fetched_data = api_data
            source_name = f"CEISA/{start_date}"
            new_kurs.is_api_sourced = True
        else:
            # Fallback ke Scraping
            scrape_success, scrape_data, scrape_msg = new_kurs._fetch_website_scraping()
            if scrape_success:
                fetched_data = scrape_data
                source_name = f"BACKUP/{start_date}"
                new_kurs.is_api_sourced = False
            else:
                # Gagal Total: Hapus draft biar ga nyampah & Return Error
                new_kurs.unlink()
                return {'status': 'error', 'msg': f"Gagal Auto-Fetch. API: {api_msg} | Web: {scrape_msg}"}

        # E. Simpan & Kunci
        new_kurs._upsert_lines(fetched_data)
        new_kurs.write({'name': source_name, 'state': 'confirmed'}) # Langsung LOCK

        # F. Ambil Nilai Kurs yang Diminta
        line = new_kurs.line_ids.filtered(lambda l: l.valuta_id.id == valuta_id)
        if line:
            return {
                'status': 'created',
                'rate': line.rate,
                'source': source_name
            }
        else:
            return {'status': 'error', 'msg': 'Data Kurs berhasil ditarik, tapi mata uang ini tidak ditemukan.'}

class ImportKursKemenkeuLine(models.Model):
    _name = 'import.kurs.kemenkeu.line'
    _description = 'Detail Nilai Kurs'

    header_id = fields.Many2one('import.kurs.kemenkeu', string='Header', ondelete='cascade')
    
    valuta_id = fields.Many2one('import.reference', string='Mata Uang', 
                                domain=[('category', '=', 'valuta')], required=True)
    
    kemenkeu_alias = fields.Char(related='valuta_id.kemenkeu_alias', readonly=False, 
                                 string='Alias Web', help="Edit disini jika nama di website Kemenkeu beda.")

    rate = fields.Float('Nilai Kurs (IDR)', required=True, digits=(12, 2))

    state = fields.Selection(related='header_id.state', store=True, string='Status Header')
    sk_number = fields.Char(related='header_id.name', string='Nomor SK', store=True)
    start_date = fields.Date(related='header_id.start_date', string='Tgl Mulai', store=True)
    end_date = fields.Date(related='header_id.end_date', string='Tgl Selesai', store=True)