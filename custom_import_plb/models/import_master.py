from odoo import models, fields, api
from odoo.exceptions import ValidationError

# --- PARTNER CUSTOM (Importir/Supplier/PLB) ---
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

from odoo import models, fields, api
from odoo.exceptions import ValidationError
import re

class ImportPartner(models.Model):
    _name = 'import.partner'
    _description = 'Data Partner Ekspor Impor'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'

    # 1. FIELD NAMA & KODE (IDENTITAS CUSTOMER)
    name = fields.Char('Nama Perusahaan', required=True, tracking=True)
    code = fields.Char('Kode Customer/Partner', tracking=True, help="Misal: CUST-001")

    # 2. ALAMAT (Dibuat tidak required di level database, logic dipindah ke onchange/constrains)
    #    Kita hilangkan required=True di sini agar Buyer bisa kosong.
    address = fields.Text('Alamat Lengkap') 
    
    # ... (Field city, contact_name, phone, email SAMA SEPERTI SEBELUMNYA) ...
    city = fields.Char('Kota', tracking=True)
    contact_name = fields.Char('Contact Person', help="Nama PIC atau narahubung", tracking=True)
    phone = fields.Char('Nomor Telepon', tracking=True)
    email = fields.Char('Email', tracking=True)

    type = fields.Selection([
        ('importir', 'Importir (Pemilik Barang)'),
        ('supplier', 'Supplier Luar Negeri'),
        ('ppjk', 'PPJK (Jasa Kepabeanan)'),
        ('plb', 'Pengusaha PLB (Gudang)'),
        ('buyer', 'Pembeli / Customer Lokal')
    ], string='Tipe Partner', required=True, default='importir', tracking=True)

    # ... (Field Identitas Lokal & Kepabeanan SAMA SEPERTI SEBELUMNYA) ...
    country_code_id = fields.Many2one('import.reference', string='Kode Negara (ISO 2)', domain=[('category', '=', 'country_code')])
    npwp = fields.Char('NPWP (15/16 Digit)', tracking=True)
    nitku = fields.Char('NITKU (22 Digit)')
    nib = fields.Char('NIB (Nomor Induk Berusaha)')
    
    identitas_type = fields.Selection([
        ('0', 'NPWP 12 Digit'),
        ('1', 'NPWP 10 Digit'),
        ('5', 'NPWP 15 Digit (Standar Baru)')
    ], string='Jenis Identitas Ceisa', default='5')

    customs_registration_no = fields.Char('Nomor Registrasi Kepabeanan (NIK)', tracking=True)
    customs_status = fields.Selection([
        ('active', 'Aktif'),
        ('suspend', 'Suspend / Blokir'),
        ('revoked', 'Dicabut')
    ], string='Status Kepabeanan', default='active', tracking=True)

    api_type = fields.Selection([
        ('u', 'API-U (Umum)'),
        ('p', 'API-P (Produsen)'),
        ('t', 'API-T (Terdaftar)'),
        ('k', 'API-K (Khusus)')
    ], string='Jenis API')
    api_number = fields.Char('Nomor API')

    # === UPDATE VALIDASI ROBUST ===
    @api.constrains('type', 'address', 'npwp', 'country_code_id')
    def _check_requirements(self):
        for rec in self:
            # 1. SKIP VALIDASI UNTUK BUYER (CUSTOMER)
            if rec.type == 'buyer':
                # Buyer bebas, tidak wajib isi alamat/npwp
                continue 

            # 2. VALIDASI UMUM (SELAIN BUYER)
            if not rec.address:
                raise ValidationError(f"Alamat Lengkap wajib diisi untuk tipe {rec.type}!")

            # 3. VALIDASI SUPPLIER LUAR NEGERI
            if rec.type == 'supplier':
                if not rec.country_code_id:
                    raise ValidationError("Untuk Supplier Luar Negeri, Kode Negara wajib diisi.")
                if rec.country_code_id.name == 'ID':
                    raise ValidationError("Supplier Luar Negeri tidak boleh memiliki kode negara 'ID'.")

            # 4. VALIDASI ENTITAS LOKAL (Importir, PLB, PPJK)
            if rec.type in ['importir', 'plb', 'ppjk']:
                if not rec.npwp:
                    raise ValidationError(f"NPWP Wajib diisi untuk tipe {rec.type}!")
                
                if rec.npwp and not rec.npwp.isdigit():
                     # Opsional: Bisa di-skip jika mau NPWP format '99.999...'
                     # raise ValidationError("NPWP harus berupa angka saja.")
                     pass
# --- PRODUK CUSTOM ---
from odoo import models, fields, api

class ImportProduct(models.Model):
    _name = 'import.product'
    _description = 'Master Barang & HS Code'
    _inherit = ['mail.thread']
    
    # 1. Code dibuat tidak wajib (required=False secara default)
    code = fields.Char('Kode Barang Internal', index=True)
    
    # 2. Name diubah jadi Text agar muat karakter banyak/panjang
    name = fields.Text('Uraian Barang (Indonesia)', required=True)
    
    hs_code = fields.Char('HS Code (8-10 Digit)', required=True)
    
    # Relasi ke referensi satuan
    uom_id = fields.Many2one('import.reference', string='Satuan Default', domain=[('category', '=', 'uom')])
    
    price_estim = fields.Float('Harga Estimasi (Satuan)',digits=(16, 3))

    # Field Tambahan Sebelumnya
    brand = fields.Char('Merk/Brand')
    lartas = fields.Boolean('Lartas?', default=False, help="Centang jika barang ini terkena aturan Lartas")
    description = fields.Text('Spesifikasi Teknis', help="Deskripsi detail barang untuk keperluan Bea Cukai")

    # >>> NEW: Penambahan Field Spesifikasi Baru
    product_type = fields.Char('Tipe')
    size = fields.Char('Ukuran')
    other_spec = fields.Char('Spesifikasi Lain')
    
    # Kondisi saya buat Selection agar datanya seragam (Baru/Bekas)
    # Jika ingin bebas ketik, bisa diganti fields.Char
    condition = fields.Selection([
        ('baru', 'Baru'),
        ('bukan_baru', 'Bukan Baru/Bekas')
    ], string='Kondisi', default='baru')

    # Optional: Gabungkan nama brand + tipe + ukuran untuk display name otomatis
    def name_get(self):
        result = []
        for rec in self:
            name = rec.name
            if rec.brand:
                name = f"[{rec.brand}] {name}"
            result.append((rec.id, name))
        return result
# --- KANTOR PABEAN ---
class ImportOffice(models.Model):
    _name = 'import.office'
    _description = 'Kantor Pabean'
    _rec_name = 'display_name'
    
    code = fields.Char('Kode Kantor', required=True)
    name = fields.Char('Nama Kantor')
    display_name = fields.Char(compute='_compute_name', store=True)

    # >>> NEW: Field tambahan
    address = fields.Text('Alamat Kantor')
    phone = fields.Char('No. Telepon')
    
    @api.depends('code', 'name')
    def _compute_name(self):
        for rec in self: rec.display_name = f"[{rec.code}] {rec.name}"

# --- PELABUHAN ---
class ImportPort(models.Model):
    _name = 'import.port'
    _description = 'Pelabuhan Dunia'
    _rec_name = 'display_name'
    
    code = fields.Char('Kode Pelabuhan', required=True)
    name = fields.Char('Nama Pelabuhan')
    
    country_id = fields.Many2one('import.reference', string='Negara Asal', 
                                        domain=[('category', '=', 'country_code')],
                                        help="Negara Asal Barang (Origin)")
    
    display_name = fields.Char(compute='_compute_name', store=True)

    # >>> NEW: Field flag lokal/internasional (opsional, ada di XML form)
    is_local = fields.Boolean('Pelabuhan Lokal', default=False)

    @api.depends('code', 'name')
    def _compute_name(self):
        for rec in self: rec.display_name = f"[{rec.code}] {rec.name}"

# --- REFERENSI GENERIK ---
class ImportReference(models.Model):
    _name = 'import.reference'
    _description = 'Referensi Umum Ceisa'
    _rec_name = 'name'
    _order = 'category, code'

    # Kategori ini sudah mencakup LIST LENGKAP permintaan Anda
    category = fields.Selection([
        # === 1. BARANG & KEMASAN ===
        ('uom', 'Satuan Barang'),
        ('packaging', 'Jenis Kemasan'),
        ('container', 'Ukuran Kontainer'),       # 20, 40, 45
        ('container_type', 'Tipe Kontainer'),    # FCL, LCL
        ('container_kind', 'Jenis Kontainer'),   # General, Reefer, Open Top
        ('goods_condition', 'Kondisi Barang'),   # Baru, Bukan Baru
        ('spec_special', 'Spesifikasi Khusus'),
        ('excise_commodity', 'Komoditi Cukai'),
        ('security_seal', 'Jenis Tanda Pengaman'),

        # === 2. DOKUMEN & LEGALITAS ===
        ('doc_type', 'Jenis Dokumen Pelengkap'),
        ('permit_type', 'Jenis Ijin'),           # Untuk Lartas
        ('id_type', 'Jenis Identitas'),          # KTP, Paspor, NPWP 15
        ('api_type', 'Jenis API'),               # API-U, API-P
        ('tutup_pu', 'Kode Tutup PU'),           # BC 1.1, BC 1.2
        ('response_code', 'Kode Respon CEISA'),
        ('status_code', 'Kode Status'),

        # === 3. LOGISTIK & GEOGRAFI ===
        ('country_code', 'Kode Negara'),
        ('region_code', 'Daerah Asal'),          # Kode Wilayah/Propinsi
        ('transport', 'Cara Angkut'),            # 1=Laut, 4=Udara
        ('transport_type', 'Jenis Pengangkutan'),
        ('incoterm', 'Incoterm'),
        ('entry_purpose', 'Tujuan Pemasukan'),
        ('delivery_dest', 'Tujuan Pengiriman'),
        ('origin_goods', 'Asal Barang'),
        ('origin_goods_ftz', 'Asal Barang FTZ'),

        # === 4. KEUANGAN & TARIF ===
        ('valuta', 'Mata Uang'),
        ('bank', 'Bank Devisa'),
        ('payment_type', 'Cara Bayar'),                  # Tunai, Berkala, LC
        ('trade_type', 'Cara Dagang'),                   # Imbal Dagang, dll
        ('transaction_type', 'Jenis Transaksi Perdagangan'),
        ('levy_type', 'Jenis Pungutan'),                 # BM, PPN, PPH
        ('tariff_type', 'Jenis Tarif'),                  # Advalorum, Spesifik
        ('facility_import', 'Fasilitas Impor'),          # Biebaskan, Keringanan
        ('facility_tariff', 'Fasilitas Tarif'),
        ('vd_type', 'Jenis VD (Voluntary Declaration)'),

        # === 5. PROSEDUR PIB ===
        ('pib_procedure', 'Jenis PIB / Prosedur'),       # Biasa, Berkala
        ('import_type', 'Kode Jenis Impor'),             # Untuk Dipakai, Sementara
        ('export_type', 'Jenis Ekspor'),
        ('tpb_type', 'Jenis TPB'),                       # KB, GB

    ], string="Kategori", required=True, index=True)
    
    code = fields.Char('Kode Ceisa', required=True, index=True)
    name = fields.Char('Uraian', required=True)
    
    description = fields.Text('Keterangan')
    active = fields.Boolean('Active', default=True)

    # --- FIELD CUSTOM ASLI ANDA (TETAP DIPERTAHANKAN) ---
    required_for_pib = fields.Boolean('Wajib untuk PIB?', default=False, 
                                help="Jika dicentang, Job Order TIDAK BISA CONFIRM sebelum dokumen ini diupload.")
    
    required_for_warehouse = fields.Boolean('Wajib untuk Gudang?', default=False,
                                help="Jika dicentang, Job Order TIDAK BISA RELEASE ke Gudang sebelum dokumen ini ada.")
    
    kemenkeu_alias = fields.Char('Kode/Nama di Web Kemenkeu')
    
    kurs_history_ids = fields.One2many(
        'import.kurs.kemenkeu.line', 
        'valuta_id', 
        string='Riwayat Kurs Pajak',
        domain=[('state', '=', 'confirmed')]
    )
    
    def name_get(self):
        # Tampilan di dropdown jadi: [KODE] NAMA
        return [(rec.id, f"[{rec.code}] {rec.name}") for rec in self]