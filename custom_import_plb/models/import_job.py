import math # [NEW] Wajib untuk fungsi ceil dan floor
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
from datetime import datetime
import random

class ImportJob(models.Model):
    _name = 'import.job'
    _description = 'Job Transaksi Import & PLB'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # --- IDENTITAS JOB ---
    name = fields.Char('No Job', required=True, copy=False, readonly=True, default='New', tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('ready', 'Ready to Send'),
        ('sent', 'Sent to Ceisa'),
        ('billing', 'Billing Issued'),
        ('paid', 'Tax Paid'),
        ('sppb', 'SPPB (Siap Keluar)'),
        ('done', 'Done (Barang Keluar)'),
        ('cancel', 'Cancelled')
    ], default='draft', string='Status', tracking=True, index=True)

    # --- CONFIGURASI DOKUMEN ---
    doc_type = fields.Selection([
        ('20', 'BC 2.0 - Impor Umum'),
        ('16', 'BC 1.6 - Masuk PLB'),
        ('28', 'BC 2.8 - Keluar PLB Lokal'),
        ('33', 'BC 3.3 - Keluar PLB Ekspor'),
        ('331', 'P3BET - Konsolidasi')
    ], string='Tipe Dokumen', required=True, tracking=True)
    
    is_intangible = fields.Boolean('Barang Tidak Berwujud', default=False)
    
    # [MODIFIED] Menggabungkan logic deteksi mode
    is_demo_mode = fields.Boolean(compute='_compute_modes')
    is_manual_mode = fields.Boolean(compute='_compute_modes')

    # --- ENTITAS (PIHAK TERKAIT) ---
    importir_id = fields.Many2one('import.partner', string='Importir (Kode 1)', domain=[('type','=','importir')])
    plb_owner_id = fields.Many2one('import.partner', string='Pengusaha PLB (Kode 3)', domain=[('type','=','plb')])
    supplier_id = fields.Many2one('import.partner', string='Supplier/Pengirim', domain=[('type','=','supplier')])
    ppjk_id = fields.Many2one('import.partner', string='PPJK (Kode 4)', domain=[('type','=','ppjk')])
    owner_id = fields.Many2one('import.partner', string='Pemilik Barang', domain=[('type','=','importir')])
    customer_id = fields.Many2one('import.partner', string='Pembeli (Customer)', 
                                  domain=[('type', '=', 'buyer')],
                                  help="Pihak pembeli lokal jika berbeda dengan Importir.")
    # --- LOKASI & PENGANGKUTAN ---
    office_id = fields.Many2one('import.office', string='KPPBC Pengawas')
    loading_port_id = fields.Many2one('import.port', string='Pelabuhan Muat')
    discharge_port_id = fields.Many2one('import.port', string='Pelabuhan Bongkar')
    transport_mode_id = fields.Many2one('import.reference', string='Cara Angkut', domain=[('category','=','transport')])
    
    # [UPDATED] Tambahan Data Legalitas Pengangkutan (Wajib untuk PIB/BC)
    bl_number = fields.Char('No. B/L (Bill of Lading)', tracking=True, help="Nomor B/L atau AWB")
    bl_date = fields.Date('Tanggal B/L', tracking=True)
    
    vessel_name = fields.Char('Nama Sarana Pengangkut (Kapal/Pesawat)')
    voyage_no = fields.Char('No. Voyage / Flight')
    arrival_date_eta = fields.Date('Perkiraan Tiba (ETA)')

   
    # --- [NEW] KONEKSI COMMERCIAL INVOICE ---
    # Menyimpan data invoice fisik yang menjadi dasar Job ini
    commercial_invoice_number = fields.Char('No. Commercial Invoice', tracking=True)
    commercial_invoice_date = fields.Date('Tgl. Commercial Invoice', tracking=True)
    
    # --- BOX 16: TRANSAKSI ---
    transaction_code = fields.Selection([
        ('LAI', 'LAI - Lainnya (T/T, Cash, Open Account)'),
        ('L/C', 'L/C - Letter of Credit'),
        ('KON', 'KON - Konsinyasi'),
        ('SLC', 'SLC - Sewa Beli (Leasing)'),
        ('BAR', 'BAR - Barter'),
        ('HBA', 'HBA - Hibah'),
    ], string='Jenis Transaksi (Box 16)', default='LAI', required=True, tracking=True)

    # Field ini opsional, biasanya hanya diisi jika pilih L/C
    transaction_no = fields.Char('Nomor L/C / Transaksi')
    transaction_date = fields.Date('Tanggal L/C')

    # --- NILAI & VALUTA ---
    valuta_id = fields.Many2one('import.reference', string='Mata Uang', domain=[('category','=','valuta')])
    ndpbm = fields.Float('NDPBM (Kurs Pajak)', default=1.0)
    
    cif = fields.Float('Nilai CIF (Asing)', required=True, default=0.0, help="Nilai sesuai Invoice/BL Header")
    freight = fields.Float('Freight', default=0.0)
    insurance = fields.Float('Asuransi', default=0.0)
    
    # --- AUTO COMPUTE TOTAL ---
    fob = fields.Float('Total FOB', compute='_compute_totals', store=True, readonly=False, tracking=True, digits=(12, 2))
    cif = fields.Float('Total CIF', compute='_compute_cif_distribution', store=True)
    
    bruto_total = fields.Float('Total Bruto (Kg)', required=True, default=0.0, help="Isi manual sesuai B/L")
    netto_total = fields.Float('Total Netto (Kg)', compute='_compute_totals', store=True)
    
    # [UPDATED] Tambahan Total Volume (Untuk mencocokkan dengan B/L)
    volume_total = fields.Float('Total Volume (m3)', compute='_compute_totals', store=True)
    package_qty = fields.Integer('Jml Kemasan', tracking=True)
    package_type_id = fields.Many2one('import.reference', string='Jenis Kemasan', 
                                 domain=[('category','=','packaging')], tracking=True)
    
    # --- DATA RESPON CEISA (Readonly) ---
    aju_number = fields.Char('Nomor Aju (26 Digit)', readonly=True, copy=False)
    nopen = fields.Char('Nomor Pendaftaran', readonly=True)
    nopen_date = fields.Date('Tanggal Nopen', readonly=True)
    sppb_no = fields.Char('Nomor SPPB', readonly=True)
    sppb_date = fields.Date('Tanggal SPPB', readonly=True)
    billing_code = fields.Char('Kode Billing', readonly=True)
    ntpn = fields.Char(string='NTPN', copy=False, tracking=True,
                       help="Nomor Transaksi Penerimaan Negara (Input setelah bayar)")
    tax_payment_date = fields.Date(
        string='Tanggal Bayar (Billing)', 
        readonly=True, 
        help="Terisi otomatis saat Finance melakukan konfirmasi pembayaran Pajak/Billing"
    )
    # --- RELATIONS (TABEL ANAK) ---
    line_ids = fields.One2many('import.job.line', 'job_id', string='Detail Barang')
    doc_ids = fields.One2many('import.job.document', 'job_id', string='Dokumen Pelengkap')
    container_ids = fields.One2many('import.job.container', 'job_id', string='Data Kontainer')
    finance_ids = fields.One2many('import.finance', 'job_id', string='Keuangan')
    logistics_ids = fields.One2many('import.logistics', 'job_id', string='Logistik')
    container_qty_total = fields.Integer(string='Jumlah Kontainer', readonly=True, 
                                         help="Total kontainer yang ditransfer dari LS")
    log_ids = fields.One2many('import.job.log', 'job_id', string='Log History')
    gate_pass_count = fields.Integer(compute='_compute_gate_pass_count', string='Jml Gate Pass')

    # =========================================================
    # [UPDATED] REKAPITULASI PAJAK (HEADER - SUM FROM LINES)
    # =========================================================
    
    # 1. Bea Masuk (BM)
    tarif_bm = fields.Float('Tarif BM (%)', digits=(12, 2), default=0.0) # Disimpan utk referensi, hitungan pakai Line
    total_bm = fields.Float('Total BM (IDR)', compute='_compute_import_taxes', store=True)

    # 2. Bea Masuk Tambahan (BMT)
    tarif_bmt = fields.Float('Tarif BMT (%)', digits=(12, 2), default=0.0)
    total_bmt = fields.Float('Total BMT (IDR)', compute='_compute_import_taxes', store=True)

    # 3. Dasar Pengenaan Pajak (Nilai Pabean)
    nilai_pabean_idr = fields.Float('Nilai Pabean (IDR)', compute='_compute_import_taxes', 
                                    store=True, help="Total CIF (Valas) x NDPBM")
    
    # 4. PPN & PPh
    tarif_ppn = fields.Float('Tarif PPN (%)', digits=(12, 2), default=11.0)
    total_ppn = fields.Float('Total PPN (IDR)', compute='_compute_import_taxes', store=True)
    
    total_ppnbm = fields.Float('Total PPNBM (IDR)', compute='_compute_import_taxes', store=True)

    tarif_pph = fields.Float('Tarif PPh (%)', digits=(12, 2), default=2.5)
    total_pph = fields.Float('Total PPh (IDR)', compute='_compute_import_taxes', store=True)

    # 5. Total Bayar Negara
    total_pajak = fields.Float('Total Pungutan', compute='_compute_import_taxes', store=True)
    
    # Field Dummy untuk kompatibilitas code lama (nilai_bm, nilai_ppn) agar tidak error xml/view lama
    # Sebaiknya dihapus nanti jika view sudah update total
    nilai_bm = fields.Float('Nilai BM (Legacy)', compute='_compute_import_taxes', store=True)
    nilai_bmt = fields.Float('Nilai BMT (Legacy)', compute='_compute_import_taxes', store=True)
    nilai_dpp = fields.Float('Nilai DPP (Legacy)', compute='_compute_import_taxes', store=True)
    nilai_ppn = fields.Float('Nilai PPN (Legacy)', compute='_compute_import_taxes', store=True)
    nilai_pph = fields.Float('Nilai PPh (Legacy)', compute='_compute_import_taxes', store=True)

    delivery_address = fields.Text(string='Alamat Pengiriman/Bongkar', 
                                   tracking=True, 
                                   help="Alamat gudang tujuan bongkar barang")
    
    delivery_date = fields.Date(string='Rencana Kirim', tracking=True)
    
    jenis_pib_id = fields.Many2one('import.reference', string='Jenis PIB', 
                                   domain=[('category', '=', 'pib_procedure')],
                                   tracking=True)

    jenis_impor_id = fields.Many2one('import.reference', string='Jenis Impor', 
                                     domain=[('category', '=', 'import_type')],
                                     tracking=True)

    cara_bayar_id = fields.Many2one('import.reference', string='Cara Bayar', 
                                    domain=[('category', '=', 'payment_type')],
                                    tracking=True)

    # --- DOKUMEN PENUTUP (MANIFEST) ---
    # Field Pilihan (Dropdown)
    tutup_pu_id = fields.Many2one('import.reference', string='Kode Tutup PU', 
                                  domain=[('category', '=', 'tutup_pu')],
                                  tracking=True)
    
    # Field BANTUAN untuk logika XML (Mengambil 'code' misal 11, 12, 14)
    # Ini otomatis terisi sesuai pilihan tutup_pu_id
    tutup_pu_code = fields.Char(related='tutup_pu_id.code', string='Kode PU (Tech)', store=True)

    # Field Inputan Nomor (Char)
    nomor_bc_11 = fields.Char('Nomor BC 1.1', tracking=True)
    nomor_bc_12 = fields.Char('Nomor BC 1.2', tracking=True)
    nomor_bc_14 = fields.Char('Nomor BC 1.4', tracking=True)
    nomor_pos = fields.Char('Nomor POS', help="Nomor Pos Manifest", tracking=True)
    
    sub_pos = fields.Char('Sub Pos', help="Sub Pos Manifest")
    tanggal_bc = fields.Date('Tanggal BC Manifest')
    # --- LOGISTIK TAMBAHAN ---
    transit_port_id = fields.Many2one('import.port', string='Pelabuhan Transit', tracking=True)
    
    country_origin_id = fields.Many2one('import.reference', string='Negara Asal', 
                                        domain=[('category', '=', 'country_code')],
                                        help="Negara Asal Barang (Origin)")
    
    ttd_place = fields.Char('Tempat', help="Kota tempat penandatanganan PIB")
    ttd_date = fields.Date('Tanggal', default=fields.Date.context_today)
    
    ttd_name = fields.Char('Nama Penandatangan')
    ttd_jabatan = fields.Char('Jabatan')

    billing_count = fields.Integer(compute='_compute_billing_count', string="Jumlah Billing")
    billing_ids = fields.One2many('import.finance', 'job_id', string='Daftar Billing')
    container_summary = fields.Char(string='Container Summary')
    
    aju_number_short = fields.Char(
        string='No Aju', 
        compute='_compute_aju_number_short', 
        store=True # Set True jika ingin bisa disearch/group by
    )
    # Trigger: Kalau ada perubahan harga, qty, atau nilai freight/ins di header
    @api.depends('line_ids.price_unit', 'line_ids.qty', 'freight', 'insurance')
    def _compute_cif_distribution(self):
        for job in self:
            lines = job.line_ids
            if not lines:
                job.cif = job.freight + job.insurance
                continue

            # 1. Hitung Total FOB Job (Sebagai Basis Pembagi)
            # Rumus: Qty * Harga Satuan
            total_fob_job = sum(line.qty * line.price_unit for line in lines)

            # Safety: Kalau FOB 0 (misal barang sample/gratis), bagi rata saja atau nolkan
            if total_fob_job == 0:
                for line in lines:
                    line.freight_amount = 0
                    line.insurance_amount = 0
                    line.cif_amount = 0
                job.cif = job.freight + job.insurance
                continue

            # 2. Siapkan Variable Penampung (Accumulator)
            total_distributed_freight = 0.0
            total_distributed_insurance = 0.0
            total_line_cif_accumulator = 0.0
            
            num_lines = len(lines)

            # 3. LOOPING DISTRIBUSI
            for index, line in enumerate(lines):
                line_subtotal = line.qty * line.price_unit
                
                # A. Hitung Rasio (Kontribusi barang ini terhadap total Job)
                ratio = line_subtotal / total_fob_job

                # B. Hitung Freight & Insurance per Baris
                if index == num_lines - 1:
                    # --- BARIS TERAKHIR (SAPU JAGAT) ---
                    # Ambil sisa selisih agar totalnya PERSIS sama dengan Header
                    l_freight = job.freight - total_distributed_freight
                    l_insurance = job.insurance - total_distributed_insurance
                else:
                    # --- BARIS BIASA ---
                    # Hitung normal pakai rasio
                    l_freight = job.freight * ratio
                    l_insurance = job.insurance * ratio

                # C. Update Penampung (Biar tau sudah berapa yang dibagi)
                total_distributed_freight += l_freight
                total_distributed_insurance += l_insurance
                
                # D. Hitung CIF per Line
                l_cif = line_subtotal + l_freight + l_insurance
                
                # E. Simpan ke Database Line
                line.update({
                    'freight_amount': l_freight,
                    'insurance_amount': l_insurance,
                    'cif_amount': l_cif
                })

                # Akumulasi CIF Line untuk total Header
                total_line_cif_accumulator += l_cif

            # 4. FINAL: Update Header CIF
            # CIF Job = Total dari bawah 
            job.cif = total_line_cif_accumulator
            
    # 2. Buat logic pemotongannya
    @api.depends('aju_number')
    def _compute_aju_number_short(self):
        for record in self:
            if record.aju_number:
                # Ambil 6 karakter dari kanan (terakhir)
                record.aju_number_short = record.aju_number[-6:]
            else:
                record.aju_number_short = ""
                
    # === [UPDATED] LOGIC HITUNG REKAP (SUM) ===
    def action_revert_to_sent(self):
        """ Fungsi untuk memaksa status kembali ke SENT agar bisa diedit ulang """
        for rec in self:
            # Opsional: Tambahkan log di chatter agar ketahuan siapa yang mengembalikan
            rec.message_post(body="Status dikembalikan ke 'Sent' secara manual untuk revisi data.")
            rec.write({'state': 'sent'})

    @api.depends('cif', 'ndpbm', 'line_ids.nilai_bm', 'line_ids.nilai_bmt', 'line_ids.nilai_ppn', 
                 'line_ids.nilai_ppnbm', 'line_ids.nilai_pph')
    def _compute_import_taxes(self):
        """
        Menjumlahkan hasil perhitungan detail dari setiap baris Job Order.
        """
        for rec in self:
            # A. Hitung Nilai Pabean Header (Untuk Referensi)
            base_cif = rec.cif
            if base_cif <= 0:
                base_cif = rec.fob + rec.freight + rec.insurance
            rec.nilai_pabean_idr = base_cif * rec.ndpbm

            # B. Sum Pajak dari Lines (Sudah Ceiling/Floor di Level Line)
            rec.total_bm = sum(rec.line_ids.mapped('nilai_bm'))
            rec.total_bmt = sum(rec.line_ids.mapped('nilai_bmt'))
            rec.total_ppn = sum(rec.line_ids.mapped('nilai_ppn'))
            rec.total_ppnbm = sum(rec.line_ids.mapped('nilai_ppnbm'))
            rec.total_pph = sum(rec.line_ids.mapped('nilai_pph'))
            
            # C. Total Pungutan
            rec.total_pajak = (
                rec.total_bm + rec.total_bmt + 
                rec.total_ppn + rec.total_ppnbm + rec.total_pph
            )

            # D. Isi Field Legacy (Agar tidak error view lama sementara)
            rec.nilai_bm = rec.total_bm
            rec.nilai_bmt = rec.total_bmt
            rec.nilai_ppn = rec.total_ppn
            rec.nilai_pph = rec.total_pph
            # DPP Header hanya estimasi kasar (karena DPP sebenarnya per line beda-beda tergantung BM)
            rec.nilai_dpp = rec.nilai_pabean_idr + rec.total_bm + rec.total_bmt 
            
    @api.onchange('importir_id')
    def _onchange_importir_id(self):
        if self.importir_id:
            self.owner_id = self.importir_id

    # --- COMPUTED FIELDS ---
    
    def _compute_modes(self):
        """ Mendeteksi apakah sistem berjalan di Demo Mode atau Manual Mode """
        mode = self.env['ir.config_parameter'].sudo().get_param('import.ceisa_mode')
        for rec in self: 
            rec.is_demo_mode = (mode == 'demo')
            rec.is_manual_mode = (mode == 'manual')

    @api.depends('line_ids.netto', 'line_ids.total_volume')
    def _compute_totals(self):
        for job in self:
            job.netto_total = sum(line.netto for line in job.line_ids)
            job.fob = sum(job.line_ids.mapped('price_subtotal'))
            # [UPDATED] Hitung Total Volume dari lines
            job.volume_total = sum(line.total_volume for line in job.line_ids)

    # --- ACTION METHODS ---
    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('import.job') or 'New'
        if not vals.get('aju_number'):
            vals['aju_number'] = f"040300-000000-{datetime.now().strftime('%Y%m%d')}-000001"
        return super(ImportJob, self).create(vals)

    def action_send_ceisa(self):
        # 1. THE IRON GATE (Double Check Validasi)
        self.action_confirm() 

        # --- [NEW] LOGIC MODE MANUAL / OFFLINE ---
        if self.is_manual_mode:
            # Bypass koneksi, langsung anggap terkirim
            self.write({'state': 'sent'})
            
            # Log Manual
            self.env['import.job.log'].create({
                'job_id': self.id,
                'name': 'Submit Manual (Portal Web)',
                'status': 'success',
                'message': 'User menandai dokumen sudah di-submit di Portal Web Ceisa.',
                'raw_response': 'MANUAL MODE - NO API CALL'
            })
            
            self.message_post(body="[MANUAL MODE] Dokumen ditandai 'Sent'. Silakan input Nopen & Billing jika sudah muncul di Portal Web.")
            return

        # 2. PROSES KIRIM KE API (Hanya jika Demo/Prod/Dev)
        connector = self.env['ceisa.connector']
        res = connector.send_document(self)
        
        # Catat Log History
        status_log = 'success' if res.get('status') == 'OK' else 'failed'
        self.env['import.job.log'].create({
            'job_id': self.id,
            'name': 'Kirim Dokumen PIB (Ceisa)',
            'status': status_log,
            'message': res.get('message', 'No Message'),
            'raw_response': str(res)
        })

        # 3. HANDLE RESPON
        if res.get('status') == 'OK':
            self.write({'state': 'sent'})
            self.message_post(body=f"Kirim Sukses! Tiket: {res.get('ticket')}")
            
            # 4. LOGIC DEMO MODE (Auto Reply Mocking)
            if self.is_demo_mode:
                nopen_dummy = f"{random.randint(100000, 999999)}"
                
                self.write({
                    'state': 'billing', 
                    'nopen': nopen_dummy,
                    'nopen_date': fields.Date.today(),
                    'billing_code': res.get('billing_simulated')
                })
                
                self.env['import.finance'].create({
                    'job_id': self.id,
                    'type': 'tax',
                    'amount': 25000000, 
                    'billing_code': res.get('billing_simulated')
                })
        else:
            self.message_post(body=f"Kirim ke Ceisa GAGAL! Cek Tab 'Log Sistem'.\nPesan: {res.get('message')}")

    # --- [NEW] ACTION MANUAL SPPB ---
    def action_manual_set_sppb(self):
        """ 
        Fungsi ini digunakan di Mode Manual.
        User menginput No SPPB dan Tanggal SPPB, lalu klik tombol ini untuk membuka gembok gudang.
        """
        self.ensure_one()
        
        # Validasi Input
        if not self.sppb_no:
            raise UserError("Nomor SPPB wajib diisi sebelum melakukan Release!")
        if not self.sppb_date:
            raise UserError("Tanggal SPPB wajib diisi!")

        # Update Status
        self.write({'state': 'sppb'})
        
        # Log & Notif
        self.message_post(body=f"[MANUAL] Status diupdate ke SPPB. No: {self.sppb_no}")
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'SPPB Confirmed (Manual)',
                'message': 'Status Job telah berubah menjadi SPPB. Akses ke Gudang dibuka.',
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'reload'}
            }
        }

    def action_confirm(self):
        """ Fungsi Validasi sebelum status berubah jadi Ready """
        errors = []

        for rec in self:
            # 1. Cek Mandatory Fields (Data Header)
            if not rec.importir_id:
                errors.append("- Data Importir wajib diisi.")
            if not rec.supplier_id:
                errors.append("- Data Supplier wajib diisi.")
            if not rec.office_id:
                errors.append("- Kantor Pabean Pengawas wajib dipilih.")
            if not rec.line_ids:
                errors.append("- Detail Barang tidak boleh kosong (Wajib isi minimal 1 barang).")
            
            # [UPDATED] Validasi Data Legalitas
            if not rec.bl_number:
                errors.append("- Nomor B/L (Bill of Lading) wajib diisi untuk kepabeanan.")

            # 2. Cek Logika Matematika (Bruto vs Netto)
            if rec.bruto_total < rec.netto_total:
                errors.append(f"- Data Aneh! Total Bruto ({rec.bruto_total} Kg) TIDAK BOLEH lebih kecil dari Netto ({rec.netto_total} Kg).")

            # 3. Cek Dokumen Wajib
            rec._check_mandatory_documents()
            
            # 4. Cek HS Code (Harus 8 digit)
            for line in rec.line_ids:
                if not line.hs_code or len(line.hs_code) < 8:
                    errors.append(f"- Barang '{line.product_id.name}': HS Code '{line.hs_code}' tidak valid (Minimal 8 digit).")

        if errors:
            raise ValidationError("Validasi Gagal! Mohon perbaiki data berikut:\n" + "\n".join(errors))
        
        # Jika lolos semua validasi -> Ganti Status
        self.write({'state': 'ready'})

    def _compute_billing_count(self):
        for rec in self:
            rec.billing_count = len(rec.billing_ids)

    def action_view_billings(self):
        """ Membuka View Billing saat Smart Button diklik """
        self.ensure_one()
        return {
            'name': _('Tagihan / Billing'),
            'type': 'ir.actions.act_window',
            'res_model': 'import.finance',
            'view_mode': 'tree,form',
            'domain': [('job_id', '=', self.id)],
            'context': {'default_job_id': self.id},
        }

    # --- MODIFIKASI TOMBOL CREATE BILLING ---
    def action_create_billing(self):
        self.ensure_one()
        
        # 1. LOGIC RINGKASAN KONTAINER (UPDATE MENGGUNAKAN KODE & SIZE 60)

        # Filter dulu container yang sudah dipilih size-nya agar tidak error
        containers = self.container_ids.filtered(lambda c: c.size_id)

        # Hitung jumlah menggunakan field 'code' (Kode Ceisa)
        # Asumsi nama field teknis Kode Ceisa di database Anda adalah 'code'
        c_20 = len(containers.filtered(lambda c: c.size_id.code == '20'))
        c_40 = len(containers.filtered(lambda c: c.size_id.code == '40'))
        c_45 = len(containers.filtered(lambda c: c.size_id.code == '45'))
        c_60 = len(containers.filtered(lambda c: c.size_id.code == '60')) # Tambahan size 60

        summary_parts = []
        if c_20 > 0: summary_parts.append(f"{c_20}x20'")
        if c_40 > 0: summary_parts.append(f"{c_40}x40'")
        if c_45 > 0: summary_parts.append(f"{c_45}x45'")
        if c_60 > 0: summary_parts.append(f"{c_60}x60'") # Tambahan size 60

        # Gabung jadi satu string
        summary_text = ", ".join(summary_parts) if summary_parts else "-"

        # Assign ke field (sesuaikan dengan nama field target Anda)
        self.container_summary = summary_text

        # 2. SIAPKAN DATA BILLING (COPY SNAPSHOT)
        billing_vals = {
            'job_id': self.id,
            # Copy Header
            'aju_number': self.aju_number,
            'nopen': self.nopen,
            'nopen_date': self.nopen_date,
            
            # Copy Entitas
            'importir_id': self.importir_id.id,
            'customer_id': self.customer_id.id, # Copy Customer juga
            
            # Copy Commercial Invoice
            'commercial_invoice_number': self.commercial_invoice_number,
            'commercial_invoice_date': self.commercial_invoice_date,

            'billing_type': 'impor',
            'state': 'draft',
            
            # Copy Nilai Pajak
            'nilai_bm': self.total_bm,
            'nilai_bmt': self.total_bmt,
            'nilai_ppn': self.total_ppn,
            'nilai_ppnbm': self.total_ppnbm,
            'nilai_pph': self.total_pph,
            
            # Copy Data Kemasan & Kontainer String
            'total_kemasan': self.package_qty,
            'kemasan_uom': self.package_type_id.code,
            'container_summary': summary_text, # <--- String Ringkasan
        }
        
        # 3. Create Record
        billing = self.env['import.finance'].create(billing_vals)

        # 4. Auto Copy Dokumen (Existing Logic)
        for doc in self.doc_ids:
            if doc.file_upload:
                self.env['import.finance.document'].create({
                    'finance_id': billing.id,
                    'type_id': doc.type_id.id,
                    'doc_no': doc.doc_no,
                    'doc_date': doc.doc_date,
                    'file_upload': doc.file_upload,
                    'file_name': doc.file_name,
                    'note': 'Auto-copy dari Job'
                })

        self.write({'state': 'billing'})
        
        return {
            'name': _('Pengajuan Billing'),
            'type': 'ir.actions.act_window',
            'res_model': 'import.finance',
            'res_id': billing.id,
            'view_mode': 'form',
            'target': 'current',
        }
        
    def _check_mandatory_documents(self):
        for rec in self:
            mandatory_types = self.env['import.reference'].search([
                ('category', '=', 'doc_type'),
                ('required_for_pib', '=', True)
            ])
            
            if not mandatory_types:
                return

            missing_errors = []
            
            for doc_type in mandatory_types:
                found_doc = rec.doc_ids.filtered(lambda d: d.type_id.id == doc_type.id)
                
                if not found_doc:
                    missing_errors.append(f"- {doc_type.name}: Belum ditambahkan.")
                else:
                    if not found_doc[0].file_upload:
                        missing_errors.append(f"- {doc_type.name}: Baris ada, tapi FILE PDF belum diupload.")

            if missing_errors:
                error_msg = "\n".join(missing_errors)
                raise ValidationError(f"GAGAL CONFIRM!\nDokumen Wajib (PIB) belum lengkap:\n{error_msg}")
    
    # 1. JALUR OTOMATIS
    def action_kurs_auto(self):
        self.ensure_one()
        if not self.valuta_id:
            raise UserError("Pilih Mata Uang (Valuta) terlebih dahulu.")
        
        # Panggil Helper di Model Sebelah
        result = self.env['import.kurs.kemenkeu'].get_or_create_automatic(
            target_date=fields.Date.context_today(self), # Pakai tanggal hari ini/aju
            valuta_id=self.valuta_id.id
        )

        if result['status'] == 'error':
            raise UserError(f"GAGAL OTOMATIS!\n{result['msg']}\n\nSilakan gunakan tombol 'Input Manual'.")
        
        # Sukses: Update & Notif
        self.ndpbm = result['rate']
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'SUKSES (Auto-Fetch)',
                'message': f"Kurs {self.valuta_id.name}: {result['rate']:,.2f}\nSumber: {result['source']}",
                'type': 'success',
                'sticky': False, # Bisa auto-close karena sukses standar
                'next': {'type': 'ir.actions.client', 'tag': 'reload'}
            }
        }

    # 2. JALUR MANUAL (WIZARD)
    def action_kurs_manual(self):
        self.ensure_one()
        if not self.valuta_id:
            raise UserError("Pilih Mata Uang dulu.")
            
        return {
            'name': 'Input Kurs Manual / Simulasi',
            'type': 'ir.actions.act_window',
            'res_model': 'import.kurs.manual.wizard',
            'view_mode': 'form',
            'target': 'new', # Pop-up
            'context': {
                'active_model': self._name,
                'active_id': self.id,
                'default_valuta_id': self.valuta_id.id,
                'default_rate_date': fields.Date.context_today(self),
            }
        }

    # [NEW] LOGIKA UTAMA: RELEASE TO WAREHOUSE
    def action_release_to_warehouse(self):
        self.ensure_one()
        
        # 1. Validasi Status (Termasuk SPPB hasil manual)
        allowed_states = ['sppb', 'done', 'paid'] 
        if self.state not in allowed_states:
            raise UserError(f"GAGAL RELEASE! Job ini statusnya masih '{self.state}'.\n"
                            "Hanya Job yang sudah SPPB atau Lunas (Paid) yang bisa diserahterimakan ke Gudang.")

        # 2. Validasi Dokumen Wajib
        required_doc_types = self.env['import.reference'].search([
            ('category', '=', 'doc_type'), ('required_for_warehouse', '=', True)
        ])
        missing_docs = []
        for doc_type in required_doc_types:
            doc_count = self.env['import.job.document'].search_count([
                ('job_id', '=', self.id), ('type_id', '=', doc_type.id)
            ])
            if doc_count == 0: missing_docs.append(doc_type.name)
        
        if missing_docs:
            raise UserError(f"DOKUMEN KURANG! Gudang butuh dokumen ini:\n- {', '.join(missing_docs)}")

        # 3. Cek Existing
        existing_prep = self.env['ops.preparation'].search([('job_id', '=', self.id)], limit=1)
        if existing_prep: return existing_prep.action_view_tickets()

        # 4. Buat Preparation Header
        total_cont = len(self.container_ids) if hasattr(self, 'container_ids') else 0
        preparation = self.env['ops.preparation'].create({
            'job_id': self.id,
            'importir_id': self.importir_id.id,
            'total_container': total_cont, 
            'state': 'draft'
        })

        # 5. TRANSFER BARANG
        if hasattr(self, 'line_ids'):
            line_vals = []
            
            for line in self.line_ids:
                line_vals.append((0, 0, {
                    'product_id': line.product_id.id,
                    'uom_invoice_id': line.uom_invoice_id.id, 
                    'qty_job': line.qty_invoice, 
                    'uom_inventory_id': line.uom_id.id, 
                    'qty_job_inventory': line.qty,
                    'conversion_id': line.conversion_id.id,
                }))
            
            preparation.write({'line_ids': line_vals})

        return {
            'effect': {'fadeout': 'slow', 'message': 'Data Terkirim ke Gudang!', 'type': 'rainbow_man'},
            'type': 'ir.actions.client', 'tag': 'reload', 
        }