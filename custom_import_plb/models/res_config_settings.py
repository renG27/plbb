from odoo import models, fields, api

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # --- SETTING KONEKSI CEISA ---
    import_ceisa_mode = fields.Selection([
        ('demo', 'DEMO (Simulasi Offline)'),
        ('dev', 'DEVELOPMENT (Sandbox API)'),
        ('prod', 'PRODUCTION (Live API)'),
        ('manual', 'MANUAL (Input Web Portal)')  # [NEW] Mode Manual Ditambahkan
    ], string="Mode Koneksi Ceisa", default='demo', config_parameter='import.ceisa_mode')

    # Gunakan Char untuk URL & Credential (JANGAN BINARY)
    import_ceisa_url = fields.Char(string="API Base URL", config_parameter='import.ceisa_url', default="https://apisdev-gw.beacukai.go.id")
    
    import_ceisa_username = fields.Char(string="Username Ceisa", config_parameter='import.ceisa_username')
    
    import_ceisa_password = fields.Char(string="Password Ceisa", config_parameter='import.ceisa_password')
    
    import_ceisa_token = fields.Char(string="API Key / Token", config_parameter='import.ceisa_token')

    @api.onchange('import_ceisa_mode')
    def _onchange_ceisa_mode(self):
        if self.import_ceisa_mode == 'dev':
            self.import_ceisa_url = "https://apisdev-gw.beacukai.go.id"
        elif self.import_ceisa_mode == 'prod':
            self.import_ceisa_url = "https://apis-gw.beacukai.go.id"
        elif self.import_ceisa_mode == 'manual':
            # [NEW] Kosongkan atau beri tanda bahwa ini offline
            self.import_ceisa_url = "OFFLINE / MANUAL MODE"
        else:
            self.import_ceisa_url = "http://localhost (Mocking)"

    def action_test_ceisa_connection(self):
        return self.env['ceisa.connector'].test_connection()