from odoo import models, fields, api

class ImportSequenceMixin(models.AbstractModel):
    _name = 'import.sequence.mixin'
    _description = 'Mixin untuk Logika Nomor Urut (1,2,3)'

    # 1. Field Sequence (Wajib ada untuk widget handle)
    sequence = fields.Integer(string='No.', default=1)

    # 2. Logic: Saat baris baru dibuat (Create), cari nomor terakhir + 1
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('sequence', 0) == 0:  # Jika sequence belum diisi/masih default
                # Cari model ini (self._name)
                # Filter berdasarkan parent (context is key here)
                # Tapi cara paling aman dan universal adalah membiarkan Odoo handle,
                # atau kita paksa hitung manual jika parent_id dikenal.
                
                # Logic simple: "Serahkan pada nasib" dulu, nanti dirapikan oleh _resequence.
                # Atau kasih default angka besar biar ditaruh paling bawah, baru diurutkan.
                vals['sequence'] = 999 
        
        records = super(ImportSequenceMixin, self).create(vals_list)
        
        # 3. [KUNCI] SETELAH CREATE, RAPIAKAN NOMORNYA!
        for record in records:
            record._resequence_by_parent()
            
        return records

    # 4. Logic: Saat user geser-geser (Write Sequence), rapikan lagi angkanya
    def write(self, vals):
        res = super(ImportSequenceMixin, self).write(vals)
        if 'sequence' in vals:
            # Jika user menggeser baris, sistem Odoo mengubah value sequence.
            # Kita panggil fungsi perapih agar angkanya cantik (1,2,3)
            self._resequence_by_parent()
        return res

    # 5. Fungsi Pembersih (Resequence Logic)
    def _resequence_by_parent(self):
        """ 
        Fungsi ini mencari 'Saudara Kandung' (Line lain dalam parent yang sama)
        Lalu mengurutkan ulang nomornya jadi 1, 2, 3 berdasarkan posisi fisik.
        """
        for record in self:
            # Cari Parent Field (Otomatis deteksi field Many2one ke header)
            parent_field = None
            for field_name, field_obj in record._fields.items():
                # Cari field yang many2one dan required (biasanya parent)
                # Atau cek nama field standard seperti 'request_id', 'job_id', 'invoice_id'
                if field_name in ['invoice_id', 'request_id', 'ls_id', 'job_id']:
                    parent_field = field_name
                    break
            
            if parent_field and record[parent_field]:
                parent_record = record[parent_field]
                # Ambil semua anak dari parent tersebut, urutkan berdasarkan sequence saat ini
                # Kita cari nama field One2many di parent yang mengarah ke model ini
                child_field = None
                for fname, fobj in parent_record._fields.items():
                    if fobj.type == 'one2many' and fobj.comodel_name == self._name:
                        child_field = fname
                        break
                
                if child_field:
                    # Ambil semua siblings (saudara)
                    siblings = parent_record[child_field].sorted(key=lambda r: r.sequence)
                    
                    # [INTI SARI] Loop dan beri nomor urut baru 1, 2, 3
                    current_seq = 1
                    for sibling in siblings:
                        if sibling.sequence != current_seq:
                            # Tulis langsung ke database (bypass write method biar ga looping infinite)
                            self.env.cr.execute(f"UPDATE {self._table} SET sequence=%s WHERE id=%s", (current_seq, sibling.id))
                            sibling.invalidate_recordset(['sequence']) # Refresh cache
                        current_seq += 1