-- Avisos sobre o arquivo como um todo (codificação, separador, reenvio do mesmo arquivo)
ALTER TABLE lotes ADD COLUMN avisos jsonb NOT NULL DEFAULT '[]';
