-- Dados iniciais do módulo Auditoria (cadastros, parâmetros, peças, tipos de defeito, pontos e limites).
-- Gerado a partir do AUDIT_FINAL (02_dados.sql); NÃO inclui veículos, auditorias, defeitos, ações nem medições (eram dados fictícios).
-- Executado só quando as tabelas de cadastro estão vazias.
-- ===================== CADASTROS =====================
insert into modelo (codigo, nome_comercial, marca) values
('C655', 'CS55', 'CAOA CHANGAN'),
('C928', 'CS75', 'CAOA CHANGAN'),
('S202', 'UNI-T', 'CAOA CHANGAN'),
('T18', 'TIGGO 8', 'CAOA CHERY'),
('T19', 'TIGGO 5', 'CAOA CHERY'),
('T1E', 'TIGGO 7', 'CAOA CHERY');

insert into cor (codigo, nome) values
('BLP', NULL), ('BLU', NULL), ('GRB', NULL), ('WAP', NULL);

insert into departamento (codigo, nome, teto_score, tipo, provisorio) values
('D1', 'LOGISTICS', 20, 'interno', false),
('D10', 'LOCAL PARTS', 20, 'externo', true),
('D11', 'CKD LOGISTICS', 20, 'externo', true),
('D2', 'BODY', 60, 'interno', false),
('D3', 'PAINT', 70, 'interno', false),
('D4', 'SMALL', 30, 'interno', false),
('D5', 'ASSEMBLY', 110, 'interno', false),
('D6', 'FAI', 30, 'interno', false),
('D7', 'DESIGN', 20, 'externo', true),
('D8', 'CHCN MAN.', 20, 'externo', true),
('D9', 'CKD PARTS', 50, 'interno', false),
('QC', 'QUALITY CONTROL', 20, 'interno', true);

insert into parametro (chave, valor_num, valor_txt, descricao, provisorio) values
('criticidades_naked', NULL, 'NO ISSUES,BAIXA,MÉDIA,ALTA', 'Níveis de criticidade do naked test, separados por vírgula', true),
('escala_score', NULL, '10,30,60,100', 'Pontuações possíveis de um defeito, separadas por vírgula', true),
('limiar_acao', 30, NULL, 'Pontuação do defeito a partir da qual a ação é aberta automaticamente', false),
('meta_air', 1, NULL, 'Meta de aprovação de air leakage', true),
('meta_alastramento', 0.75, NULL, 'Meta de aprovação de alastramento', false),
('meta_camada', 0.95, NULL, 'Meta de aprovação de camada de pintura', false),
('meta_cor', 0.75, NULL, 'Meta de aprovação de cor', false),
('meta_gap_flush', 0.85, NULL, 'Meta de aprovação de Gap e Flush (OBJ do BI)', false),
('meta_porta', 1, NULL, 'Meta de aprovação de fechamento de porta', true),
('meta_score_veiculo', 600, NULL, 'Teto de pontos de demérito por veículo', false),
('meta_torque', 1, NULL, 'Meta de aprovação de torque', false),
('paralelismo_max', 1, NULL, 'Diferença máxima entre LH e RH no Gap (paralelismo)', false);

insert into meta_anual (ano, volume_producao, taxa_auditoria) values
(2026, 100000, 0.003),
(2027, 120000, 0.003);

insert into peca_catalogo (codigo, nome, regiao, grupo, ordem, ativo) values
('PCH FR', 'Para-choque dianteiro', 'EXTERIOR', 'Frente', 10, true),
('CAPO', 'Capô', 'EXTERIOR', 'Frente', 11, true),
('FAROL LH', 'Farol LH', 'EXTERIOR', 'Frente', 12, true),
('FAROL RH', 'Farol RH', 'EXTERIOR', 'Frente', 13, true),
('PARA-BRISA', 'Para-brisa', 'EXTERIOR', 'Frente', 14, true),
('PRL LH', 'Para-lama dianteiro LH', 'EXTERIOR', 'Lateral LH', 20, true),
('PT FR LH', 'Porta dianteira LH', 'EXTERIOR', 'Lateral LH', 21, true),
('PT RR LH', 'Porta traseira LH', 'EXTERIOR', 'Lateral LH', 22, true),
('LAT LH', 'Lateral traseira LH', 'EXTERIOR', 'Lateral LH', 23, true),
('PORTINHOLA', 'Portinhola de combustível', 'EXTERIOR', 'Lateral LH', 24, true),
('SLR LH', 'Soleira LH', 'EXTERIOR', 'Lateral LH', 25, true),
('RETROVISOR LH', 'Retrovisor LH', 'EXTERIOR', 'Lateral LH', 26, true),
('RODA FR LH', 'Roda dianteira LH', 'EXTERIOR', 'Lateral LH', 27, true),
('RODA RR LH', 'Roda traseira LH', 'EXTERIOR', 'Lateral LH', 28, true),
('PRL RH', 'Para-lama dianteiro RH', 'EXTERIOR', 'Lateral RH', 30, true),
('PT FR RH', 'Porta dianteira RH', 'EXTERIOR', 'Lateral RH', 31, true),
('PT RR RH', 'Porta traseira RH', 'EXTERIOR', 'Lateral RH', 32, true),
('LAT RH', 'Lateral traseira RH', 'EXTERIOR', 'Lateral RH', 33, true),
('SLR RH', 'Soleira RH', 'EXTERIOR', 'Lateral RH', 34, true),
('RETROVISOR RH', 'Retrovisor RH', 'EXTERIOR', 'Lateral RH', 35, true),
('RODA FR RH', 'Roda dianteira RH', 'EXTERIOR', 'Lateral RH', 36, true),
('RODA RR RH', 'Roda traseira RH', 'EXTERIOR', 'Lateral RH', 37, true),
('TETO', 'Teto', 'EXTERIOR', 'Topo', 40, true),
('SPL', 'Spoiler', 'EXTERIOR', 'Topo', 41, true),
('VIGIA', 'Vidro traseiro (vigia)', 'EXTERIOR', 'Traseira', 50, true),
('TPM', 'Tampa do porta-malas', 'EXTERIOR', 'Traseira', 51, true),
('LANTERNA LH', 'Lanterna LH', 'EXTERIOR', 'Traseira', 52, true),
('LANTERNA RH', 'Lanterna RH', 'EXTERIOR', 'Traseira', 53, true),
('PCH RR', 'Para-choque traseiro', 'EXTERIOR', 'Traseira', 54, true),
('PAINEL DE INSTRUMENTOS', 'Painel de instrumentos', 'INTERIOR', 'Interior', 60, true),
('CONSOLE CENTRAL', 'Console central', 'INTERIOR', 'Interior', 61, true),
('VOLANTE', 'Volante', 'INTERIOR', 'Interior', 62, true),
('BANCO DIANTEIRO', 'Banco dianteiro', 'INTERIOR', 'Interior', 63, true),
('BANCO TRASEIRO', 'Banco traseiro', 'INTERIOR', 'Interior', 64, true),
('FORRO DE TETO', 'Forro de teto', 'INTERIOR', 'Interior', 65, true),
('FORRO DE PORTA', 'Forro de porta', 'INTERIOR', 'Interior', 66, true),
('CARPETE', 'Carpete', 'INTERIOR', 'Interior', 67, true),
('MOTOR', 'Motor', 'COFRE DO MOTOR', 'Cofre', 70, true),
('BATERIA', 'Bateria', 'COFRE DO MOTOR', 'Cofre', 71, true),
('CHICOTE ELÉTRICO', 'Chicote elétrico', 'COFRE DO MOTOR', 'Cofre', 72, true),
('RESERVATÓRIOS', 'Reservatórios de fluido', 'COFRE DO MOTOR', 'Cofre', 73, true),
('CARPETE PORTA-MALAS', 'Carpete do porta-malas', 'PORTA-MALAS', 'Porta-malas', 80, true),
('FORRO LATERAL PORTA-MALAS', 'Forro lateral do porta-malas', 'PORTA-MALAS', 'Porta-malas', 81, true),
('ESTEPE', 'Estepe e ferramentas', 'PORTA-MALAS', 'Porta-malas', 82, true);

insert into defeito_tipo (id, classe, nome, ordem, ativo, provisorio) values
(1, 'APARÊNCIA', 'Avaria', 1, true, true),
(2, 'APARÊNCIA', 'Risco', 2, true, true),
(3, 'APARÊNCIA', 'Amassado', 3, true, true),
(4, 'APARÊNCIA', 'Defeito de pintura', 4, true, true),
(5, 'APARÊNCIA', 'Mancha', 5, true, true),
(6, 'APARÊNCIA', 'Sujeira / contaminação', 6, true, true),
(7, 'APARÊNCIA', 'Folga / desalinhamento', 7, true, true),
(8, 'APARÊNCIA', 'Rebarba', 8, true, true),
(9, 'APARÊNCIA', 'Peça danificada', 9, true, true),
(10, 'FUNCIONAL', 'Não funciona', 1, true, true),
(11, 'FUNCIONAL', 'Mau funcionamento', 2, true, true),
(12, 'FUNCIONAL', 'Ruído', 3, true, true),
(13, 'FUNCIONAL', 'Infiltração de água', 4, true, true),
(14, 'FUNCIONAL', 'Vazamento', 5, true, true),
(15, 'FUNCIONAL', 'Fixação solta', 6, true, true),
(16, 'FUNCIONAL', 'Falha elétrica', 7, true, true),
(17, 'FUNCIONAL', 'Peça faltante', 8, true, true),
(18, 'FUNCIONAL', 'Encaixe incompleto', 9, true, true);
insert into caracteristica (id, processo, nome, unidade, itens, ordem) values
(1, 'AIR LEAKAGE', 'Volume Flow', NULL, '[]', 1),
(2, 'FECHAMENTO DE PORTA', 'Velocidade de fechamento', 'm/s', '["PORTA FR LH","PORTA RR LH","PORTA RR RH","PORTA FR RH"]', 1);
insert into especificacao (id, caracteristica_id, modelo_codigo, minimo, maximo, vigencia_inicio, origem) values
(1, 1, 'T19', 0, 47.19, '2000-01-01', 'Power BI AUDIT FINAL'),
(2, 1, 'T18', 0, 47.19, '2000-01-01', 'Power BI AUDIT FINAL'),
(3, 1, 'T1E', 0, 56.63, '2000-01-01', 'Power BI AUDIT FINAL'),
(4, 1, 'C655', 46, 58, '2000-01-01', 'Power BI AUDIT FINAL'),
(5, 1, 'C928', 46, 58, '2000-01-01', 'Power BI AUDIT FINAL'),
(6, 1, 'S202', 0, 60, '2000-01-01', 'Power BI AUDIT FINAL'),
(7, 2, NULL, NULL, 1.33, '2000-01-01', 'Especificação da marca');
insert into ponto_medicao (processo,codigo,nome,grupo,x,y,orientacao,espelhar,ordem,ativo,provisorio) values
('CAMADA','P01','Ponto 1','PRL LH',210.2,154,NULL,0,1,1,0),
('CAMADA','P02','Ponto 2','PRL LH',261.8,154,NULL,0,2,1,0),
('CAMADA','P03','Ponto 3','PT FR LH',201.6,281,NULL,0,3,1,0),
('CAMADA','P04','Ponto 4','PT FR LH',236,281,NULL,0,4,1,0),
('CAMADA','P05','Ponto 5','PT FR LH',270.4,281,NULL,0,5,1,0),
('CAMADA','P06','Ponto 6','PT FR LH',201.6,311,NULL,0,6,1,0),
('CAMADA','P07','Ponto 7','PT FR LH',236,311,NULL,0,7,1,0),
('CAMADA','P08','Ponto 8','PT FR LH',270.4,311,NULL,0,8,1,0),
('CAMADA','P09','Ponto 9','PT FR LH',201.6,341,NULL,0,9,1,0),
('CAMADA','P10','Ponto 10','PT FR LH',236,341,NULL,0,10,1,0),
('CAMADA','P11','Ponto 11','PT FR LH',270.4,341,NULL,0,11,1,0),
('CAMADA','P12','Ponto 12','PT RR LH',201.6,430.8,NULL,0,12,1,0),
('CAMADA','P13','Ponto 13','PT RR LH',236,430.8,NULL,0,13,1,0),
('CAMADA','P14','Ponto 14','PT RR LH',270.4,430.8,NULL,0,14,1,0),
('CAMADA','P15','Ponto 15','PT RR LH',201.6,458,NULL,0,15,1,0),
('CAMADA','P16','Ponto 16','PT RR LH',236,458,NULL,0,16,1,0),
('CAMADA','P17','Ponto 17','PT RR LH',270.4,458,NULL,0,17,1,0),
('CAMADA','P18','Ponto 18','PT RR LH',201.6,485.2,NULL,0,18,1,0),
('CAMADA','P19','Ponto 19','PT RR LH',236,485.2,NULL,0,19,1,0),
('CAMADA','P20','Ponto 20','PT RR LH',270.4,485.2,NULL,0,20,1,0),
('CAMADA','P21','Ponto 21','LAT LH',210.2,579,NULL,0,21,1,0),
('CAMADA','P22','Ponto 22','LAT LH',261.8,579,NULL,0,22,1,0),
('CAMADA','P23','Ponto 23','TPM LH',430,582,NULL,0,23,1,0),
('CAMADA','P24','Ponto 24','TPM RH',570,582,NULL,0,24,1,0),
('CAMADA','P25','Ponto 25','LAT RH',738.2,579,NULL,0,25,1,0),
('CAMADA','P26','Ponto 26','LAT RH',789.8,579,NULL,0,26,1,0),
('CAMADA','P27','Ponto 27','PT RR RH',729.6,430.8,NULL,0,27,1,0),
('CAMADA','P28','Ponto 28','PT RR RH',764,430.8,NULL,0,28,1,0),
('CAMADA','P29','Ponto 29','PT RR RH',798.4,430.8,NULL,0,29,1,0),
('CAMADA','P30','Ponto 30','PT RR RH',729.6,458,NULL,0,30,1,0),
('CAMADA','P31','Ponto 31','PT RR RH',764,458,NULL,0,31,1,0),
('CAMADA','P32','Ponto 32','PT RR RH',798.4,458,NULL,0,32,1,0),
('CAMADA','P33','Ponto 33','PT RR RH',729.6,485.2,NULL,0,33,1,0),
('CAMADA','P34','Ponto 34','PT RR RH',764,485.2,NULL,0,34,1,0),
('CAMADA','P35','Ponto 35','PT RR RH',798.4,485.2,NULL,0,35,1,0),
('CAMADA','P36','Ponto 36','PT FR RH',729.6,281,NULL,0,36,1,0),
('CAMADA','P37','Ponto 37','PT FR RH',764,281,NULL,0,37,1,0),
('CAMADA','P38','Ponto 38','PT FR RH',798.4,281,NULL,0,38,1,0),
('CAMADA','P39','Ponto 39','PT FR RH',729.6,311,NULL,0,39,1,0),
('CAMADA','P40','Ponto 40','PT FR RH',764,311,NULL,0,40,1,0),
('CAMADA','P41','Ponto 41','PT FR RH',798.4,311,NULL,0,41,1,0),
('CAMADA','P42','Ponto 42','PT FR RH',729.6,341,NULL,0,42,1,0),
('CAMADA','P43','Ponto 43','PT FR RH',764,341,NULL,0,43,1,0),
('CAMADA','P44','Ponto 44','PT FR RH',798.4,341,NULL,0,44,1,0),
('CAMADA','P45','Ponto 45','PRL RH',738.2,154,NULL,0,45,1,0),
('CAMADA','P46','Ponto 46','PRL RH',789.8,154,NULL,0,46,1,0),
('CAMADA','P47','Ponto 47','CAPO RH',579.3,154,NULL,0,47,1,0),
('CAMADA','P48','Ponto 48','CAPO RH',607.3,154,NULL,0,48,1,0),
('CAMADA','P49','Ponto 49','CAPO CT',486,154,NULL,0,49,1,0),
('CAMADA','P50','Ponto 50','CAPO CT',514,154,NULL,0,50,1,0),
('CAMADA','P51','Ponto 51','CAPO LH',392.7,154,NULL,0,51,1,0),
('CAMADA','P52','Ponto 52','CAPO LH',420.7,154,NULL,0,52,1,0),
('CAMADA','P53','Ponto 53','SLR FR LH',131,280.9,NULL,0,53,1,0),
('CAMADA','P54','Ponto 54','SLR FR LH',131,336.1,NULL,0,54,1,0),
('CAMADA','P55','Ponto 55','SLR RR LH',131,425.9,NULL,0,55,1,0),
('CAMADA','P56','Ponto 56','SLR RR LH',131,481.1,NULL,0,56,1,0),
('CAMADA','P57','Ponto 57','SLR FR RH',869,280.9,NULL,0,57,1,0),
('CAMADA','P58','Ponto 58','SLR FR RH',869,336.1,NULL,0,58,1,0),
('CAMADA','P59','Ponto 59','SLR RR RH',869,425.9,NULL,0,59,1,0),
('CAMADA','P60','Ponto 60','SLR RR RH',869,481.1,NULL,0,60,1,0),
('CAMADA','P61','Ponto 61','TT RH',538.4,388,NULL,0,61,1,0),
('CAMADA','P62','Ponto 62','TT RH',564,388,NULL,0,62,1,0),
('CAMADA','P63','Ponto 63','TT RH',589.6,388,NULL,0,63,1,0),
('CAMADA','P64','Ponto 64','TT LH',410.4,388,NULL,0,64,1,0),
('CAMADA','P65','Ponto 65','TT LH',436,388,NULL,0,65,1,0),
('CAMADA','P66','Ponto 66','TT LH',461.6,388,NULL,0,66,1,0),
('COR','C00','CAPO CENTRAL','CAPO CENTRAL',500,154,NULL,0,0,1,0),
('COR','C01','CAPO / PRL RH','CAPO / PRL RH',640,154,NULL,0,1,1,0),
('COR','C02','CAPO / PRL LH','CAPO / PRL LH',360,154,NULL,0,2,1,0),
('COR','C03','PCH FR / PRL LH','PCH FR / PRL LH',236,78,NULL,0,3,1,0),
('COR','C04','PRL LH / PT FR LH','PRL LH / PT FR LH',236,233,NULL,0,4,1,0),
('COR','C05','PT FR LH / PT RR LH','PT FR LH / PT RR LH',236,388,NULL,0,5,1,0),
('COR','C06','PT RR LH / LAT LH','PT RR LH / LAT LH',236,528,NULL,0,6,1,0),
('COR','C07','LAT LH / PORTINHOLA','LAT LH / PORTINHOLA',190,585,NULL,0,7,1,0),
('COR','C08','LAT LH / PCH RR','LAT LH / PCH RR',236,628,NULL,0,8,1,0),
('COR','C09','QTR LH INF / TPM','QTR LH INF / TPM',360,600,NULL,0,9,1,0),
('COR','C10','PCH RR LH / TPM','PCH RR LH / TPM',420,640,NULL,0,10,1,0),
('COR','C11','PCH RR RH / TPM','PCH RR RH / TPM',580,640,NULL,0,11,1,0),
('COR','C12','QTR RH INF / TPM','QTR RH INF / TPM',640,600,NULL,0,12,1,0),
('COR','C13','LAT RH / PCH RR','LAT RH / PCH RR',764,628,NULL,0,13,1,0),
('COR','C14','PT RR RH / LAT RH','PT RR RH / LAT RH',764,528,NULL,0,14,1,0),
('COR','C15','PT FR RH / PT RR RH','PT FR RH / PT RR RH',764,388,NULL,0,15,1,0),
('COR','C16','PRL RH / PT FR RH','PRL RH / PT FR RH',764,233,NULL,0,16,1,0),
('COR','C17','PCH FR / PRL RH','PCH FR / PRL RH',764,78,NULL,0,17,1,0),
('COR','C18','QTR LH SUP / SPL','QTR LH SUP / SPL',380,532,NULL,0,18,1,0),
('COR','C19','QTR RH SUP / SPL','QTR RH SUP / SPL',620,532,NULL,0,19,1,0),
('ALASTRAMENTO','CAPO 1','CAPO 1','PAINT',420,120,'H',0,0,1,0),
('ALASTRAMENTO','CAPO 2','CAPO 2','PAINT',500,120,'H',0,1,1,0),
('ALASTRAMENTO','CAPO 3','CAPO 3','PAINT',580,120,'H',0,2,1,0),
('ALASTRAMENTO','CAPO','CAPO','PAINT',500,190,'H',0,3,1,0),
('ALASTRAMENTO','LAT LH','LAT LH','PAINT',236,579,'V',0,4,1,0),
('ALASTRAMENTO','LAT PORTINHOLA','LAT PORTINHOLA','PAINT',215,600,'V',0,5,1,0),
('ALASTRAMENTO','PORTINHOLA','PORTINHOLA','PAINT',190,570,'V',0,6,1,0),
('ALASTRAMENTO','LAT RH','LAT RH','PAINT',764,579,'V',0,7,1,0),
('ALASTRAMENTO','PCH FR LH','PCH FR LH','SMALL',400,37,'V',0,8,1,0),
('ALASTRAMENTO','PCH FR LH 2','PCH FR LH 2','SMALL',440,37,'V',0,9,1,0),
('ALASTRAMENTO','PCH FR RH','PCH FR RH','SMALL',600,37,'V',0,10,1,0),
('ALASTRAMENTO','PCH FR RH 2','PCH FR RH 2','SMALL',560,37,'V',0,11,1,0),
('ALASTRAMENTO','PCH RR LH','PCH RR LH','SMALL',400,663,'V',0,12,1,0),
('ALASTRAMENTO','PCH RR LH 2','PCH RR LH 2','SMALL',440,663,'V',0,13,1,0),
('ALASTRAMENTO','PCH RR RH','PCH RR RH','SMALL',600,663,'V',0,14,1,0),
('ALASTRAMENTO','PCH RR RH 2','PCH RR RH 2','SMALL',560,663,'V',0,15,1,0),
('ALASTRAMENTO','PRL FR LH','PRL FR LH','PAINT',236,154,'V',0,16,1,0),
('ALASTRAMENTO','PRL FR LH 2','PRL FR LH 2','PAINT',236,188,'V',0,17,1,0),
('ALASTRAMENTO','PRL FR RH','PRL FR RH','PAINT',764,154,'V',0,18,1,0),
('ALASTRAMENTO','PRL FR RH 2','PRL FR RH 2','PAINT',764,188,'V',0,19,1,0),
('ALASTRAMENTO','PT FR LH','PT FR LH','PAINT',236,311,'V',0,20,1,0),
('ALASTRAMENTO','PT FR LH 2','PT FR LH 2','PAINT',236,345,'V',0,21,1,0),
('ALASTRAMENTO','PT FR RH','PT FR RH','PAINT',764,311,'V',0,22,1,0),
('ALASTRAMENTO','PT FR RH 2','PT FR RH 2','PAINT',764,345,'V',0,23,1,0),
('ALASTRAMENTO','PT RR LH','PT RR LH','PAINT',236,458,'V',0,24,1,0),
('ALASTRAMENTO','PT RR LH 2','PT RR LH 2','PAINT',236,492,'V',0,25,1,0),
('ALASTRAMENTO','PT RR RH','PT RR RH','PAINT',764,458,'V',0,26,1,0),
('ALASTRAMENTO','PT RR RH 2','PT RR RH 2','PAINT',764,492,'V',0,27,1,0),
('ALASTRAMENTO','SPL RH','SPL RH','SMALL',580,508,'H',0,28,1,0),
('ALASTRAMENTO','SPL LH','SPL LH','SMALL',420,508,'H',0,29,1,0),
('ALASTRAMENTO','TPM RH','TPM RH','PAINT',570,582,'V',0,30,1,0),
('ALASTRAMENTO','TPM LH','TPM LH','PAINT',430,582,'V',0,31,1,0),
('GAP','G01','Capô × para-lama',NULL,352,154,NULL,1,1,1,1),
('FLUSH','F01','Capô × para-lama',NULL,352,154,NULL,1,1,1,1),
('GAP','G02','Capô × farol',NULL,392,76,NULL,1,2,1,1),
('FLUSH','F02','Capô × farol',NULL,392,76,NULL,1,2,1,1),
('GAP','G03','Farol × para-lama',NULL,338,66,NULL,1,3,1,1),
('FLUSH','F03','Farol × para-lama',NULL,338,66,NULL,1,3,1,1),
('GAP','G04','Para-choque dianteiro × para-lama',NULL,250,70,NULL,1,4,1,1),
('FLUSH','F04','Para-choque dianteiro × para-lama',NULL,250,70,NULL,1,4,1,1),
('GAP','G05','Para-lama × porta dianteira',NULL,236,233,NULL,1,5,1,1),
('FLUSH','F05','Para-lama × porta dianteira',NULL,236,233,NULL,1,5,1,1),
('GAP','G06','Porta dianteira × porta traseira',NULL,236,388,NULL,1,6,1,1),
('FLUSH','F06','Porta dianteira × porta traseira',NULL,236,388,NULL,1,6,1,1),
('GAP','G07','Porta traseira × lateral',NULL,236,528,NULL,1,7,1,1),
('FLUSH','F07','Porta traseira × lateral',NULL,236,528,NULL,1,7,1,1),
('GAP','G08','Porta dianteira × coluna A',NULL,318,262,NULL,1,8,1,1),
('FLUSH','F08','Porta dianteira × coluna A',NULL,318,262,NULL,1,8,1,1),
('GAP','G09','Lateral × tampa traseira',NULL,352,548,NULL,1,9,1,1),
('FLUSH','F09','Lateral × tampa traseira',NULL,352,548,NULL,1,9,1,1),
('GAP','G10','Lateral × lanterna',NULL,326,584,NULL,1,10,1,1),
('FLUSH','F10','Lateral × lanterna',NULL,326,584,NULL,1,10,1,1),
('GAP','G11','Tampa traseira × lanterna',NULL,368,600,NULL,1,11,1,1),
('FLUSH','F11','Tampa traseira × lanterna',NULL,368,600,NULL,1,11,1,1),
('GAP','G12','Para-choque traseiro × lateral',NULL,250,632,NULL,1,12,1,1),
('FLUSH','F12','Para-choque traseiro × lateral',NULL,250,632,NULL,1,12,1,1),
('FECHAMENTO DE PORTA','PORTA FR LH','Porta FR LH','PT FR LH',236,311,NULL,0,0,1,0),
('FECHAMENTO DE PORTA','PORTA RR LH','Porta RR LH','PT RR LH',236,458,NULL,0,1,1,0),
('FECHAMENTO DE PORTA','PORTA RR RH','Porta RR RH','PT RR RH',764,458,NULL,0,2,1,0),
('FECHAMENTO DE PORTA','PORTA FR RH','Porta FR RH','PT FR RH',764,311,NULL,0,3,1,0),
('TORQUE','J01','Porca da roda',NULL,NULL,NULL,NULL,0,0,1,1),
('TORQUE','J02','Fixação do cinto de segurança',NULL,NULL,NULL,NULL,0,1,1,1),
('TORQUE','J03','Fixação do banco dianteiro',NULL,NULL,NULL,NULL,0,2,1,1);
insert into caracteristica (id,processo,nome,unidade,itens,ordem) values
(3,'GAP','Gap','mm','[]',1),
(4,'FLUSH','Flush','mm','[]',1),
(5,'CAMADA','Espessura','µm','[]',1),
(6,'ALASTRAMENTO','LW',NULL,'[]',1),
(7,'ALASTRAMENTO','SW',NULL,'[]',2),
(8,'ALASTRAMENTO','CF',NULL,'[]',3),
(9,'ALASTRAMENTO','DOI',NULL,'[]',4),
(10,'ALASTRAMENTO','OP',NULL,'[]',5),
(11,'TORQUE','Torque','Nm','[]',1),
(12,'TORQUE','Ângulo','°','[]',2),
(13,'COR','DL 25°',NULL,'[]',1),
(14,'COR','DL 45°',NULL,'[]',2),
(15,'COR','DL 75°',NULL,'[]',3),
(16,'COR','DA 25°',NULL,'[]',4),
(17,'COR','DA 45°',NULL,'[]',5),
(18,'COR','DA 75°',NULL,'[]',6),
(19,'COR','DB 25°',NULL,'[]',7),
(20,'COR','DB 45°',NULL,'[]',8),
(21,'COR','DB 75°',NULL,'[]',9);
insert into especificacao (caracteristica_id,minimo,maximo,nominal,item,cor_codigo,orientacao,provisorio,origem) values
(5,98,172,NULL,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,106,172,NULL,NULL,'WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,98,160,NULL,NULL,'GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,98,160,NULL,NULL,'BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,98,160,NULL,NULL,'BLU',NULL,0,'Power BI AUDIT FINAL'),
(6,NULL,15,NULL,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(7,NULL,25,NULL,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(9,80,NULL,NULL,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(10,35,NULL,NULL,NULL,NULL,'V',0,'Power BI AUDIT FINAL'),
(10,45,NULL,NULL,NULL,NULL,'H',0,'Power BI AUDIT FINAL'),
(8,42,NULL,NULL,NULL,'WAP','V',0,'Power BI AUDIT FINAL'),
(8,52,NULL,NULL,NULL,'WAP','H',0,'Power BI AUDIT FINAL'),
(8,45,NULL,NULL,NULL,'GRB','V',0,'Power BI AUDIT FINAL'),
(8,55,NULL,NULL,NULL,'GRB','H',0,'Power BI AUDIT FINAL'),
(8,47,NULL,NULL,NULL,'BLP','V',0,'Power BI AUDIT FINAL'),
(8,57,NULL,NULL,NULL,'BLP','H',0,'Power BI AUDIT FINAL'),
(8,47,NULL,NULL,NULL,'BLU','V',0,'Power BI AUDIT FINAL'),
(8,57,NULL,NULL,NULL,'BLU','H',0,'Power BI AUDIT FINAL'),
(11,108,132,120,'J01',NULL,NULL,1,'EXEMPLO - substituir pela junta oficial'),
(11,40.5,49.5,45,'J02',NULL,NULL,1,'EXEMPLO - substituir pela junta oficial'),
(11,45,55,50,'J03',NULL,NULL,1,'EXEMPLO - substituir pela junta oficial'),
(5,44,172,NULL,'P53',NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P54',NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P55',NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P56',NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P57',NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P58',NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P59',NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P60',NULL,NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P53','WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P54','WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P55','WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P56','WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P57','WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P58','WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P59','WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,172,NULL,'P60','WAP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P53','GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P54','GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P55','GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P56','GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P57','GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P58','GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P59','GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P60','GRB',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P53','BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P54','BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P55','BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P56','BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P57','BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P58','BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P59','BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P60','BLP',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P53','BLU',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P54','BLU',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P55','BLU',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P56','BLU',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P57','BLU',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P58','BLU',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P59','BLU',NULL,0,'Power BI AUDIT FINAL'),
(5,44,160,NULL,'P60','BLU',NULL,0,'Power BI AUDIT FINAL'),
(13,-3,3,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(14,-3,3,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(15,-3,3,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(16,-1,1,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(17,-1,1,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(18,-1,1,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(19,-1,1,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(20,-1,1,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(21,-1,1,0,NULL,NULL,NULL,0,'Power BI AUDIT FINAL'),
(13,-3,0,0,NULL,'GRB',NULL,0,'Power BI AUDIT FINAL'),
(14,-3,0,0,NULL,'GRB',NULL,0,'Power BI AUDIT FINAL'),
(15,-3,0,0,NULL,'GRB',NULL,0,'Power BI AUDIT FINAL'),
(3,3.2,4.8,4,'G01',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G02',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G03',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G04',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G05',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G06',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G07',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G08',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G09',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G10',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G11',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(3,3.2,4.8,4,'G12',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F01',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F02',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F03',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F04',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F05',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F06',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F07',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F08',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F09',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F10',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F11',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial'),
(4,-1,1,0,'F12',NULL,NULL,1,'EXEMPLO - substituir pela especificação oficial');

-- ===================== FASES (PP1, PP2, PP3) E ORDEM DAS PEÇAS =====================
update departamento set teto_pp1 = teto_score, teto_pp2 = teto_score, teto_pp3 = teto_score;
insert or ignore into parametro (chave, valor_num, descricao, provisorio)
select 'meta_score_' || f.fase, p.valor_num, 'Teto de pontos de demérito por veículo (' || upper(f.fase) || ')', 1
  from parametro p join (select 'pp1' as fase union all select 'pp2' union all select 'pp3') f
 where p.chave = 'meta_score_veiculo';

update peca_catalogo set zona = 1, seq = 1 where codigo = 'BATERIA';
update peca_catalogo set zona = 1, seq = 2 where codigo = 'MOTOR';
update peca_catalogo set zona = 1, seq = 3 where codigo = 'CHICOTE ELÉTRICO';
update peca_catalogo set zona = 1, seq = 4 where codigo = 'RESERVATÓRIOS';
update peca_catalogo set zona = 2, seq = 1 where codigo = 'PCH FR';
update peca_catalogo set zona = 2, seq = 2 where codigo = 'CAPO';
update peca_catalogo set zona = 2, seq = 3 where codigo = 'PARA-BRISA';
update peca_catalogo set zona = 2, seq = 4 where codigo = 'TETO';
update peca_catalogo set zona = 2, seq = 5 where codigo = 'FAROL LH';
update peca_catalogo set zona = 2, seq = 6 where codigo = 'FAROL RH';
update peca_catalogo set zona = 3, seq = 1 where codigo = 'PRL LH';
update peca_catalogo set zona = 3, seq = 2 where codigo = 'RODA FR LH';
update peca_catalogo set zona = 4, seq = 1 where codigo = 'PT FR LH';
update peca_catalogo set zona = 4, seq = 2 where codigo = 'RETROVISOR LH';
update peca_catalogo set zona = 4, seq = 3 where codigo = 'FORRO DE PORTA';
update peca_catalogo set zona = 4, seq = 4 where codigo = 'SLR LH';
update peca_catalogo set zona = 5, seq = 1 where codigo = 'PAINEL DE INSTRUMENTOS';
update peca_catalogo set zona = 5, seq = 2 where codigo = 'VOLANTE';
update peca_catalogo set zona = 5, seq = 3 where codigo = 'BANCO DIANTEIRO';
update peca_catalogo set zona = 5, seq = 4 where codigo = 'CONSOLE CENTRAL';
update peca_catalogo set zona = 5, seq = 5 where codigo = 'CARPETE';
update peca_catalogo set zona = 5, seq = 6 where codigo = 'FORRO DE TETO';
update peca_catalogo set zona = 6, seq = 1 where codigo = 'PT RR LH';
update peca_catalogo set zona = 7, seq = 1 where codigo = 'BANCO TRASEIRO';
update peca_catalogo set zona = 8, seq = 1 where codigo = 'LAT LH';
update peca_catalogo set zona = 8, seq = 2 where codigo = 'RODA RR LH';
update peca_catalogo set zona = 9, seq = 1 where codigo = 'CARPETE PORTA-MALAS';
update peca_catalogo set zona = 9, seq = 2 where codigo = 'FORRO LATERAL PORTA-MALAS';
update peca_catalogo set zona = 9, seq = 3 where codigo = 'ESTEPE';
update peca_catalogo set zona = 10, seq = 1 where codigo = 'TPM';
update peca_catalogo set zona = 10, seq = 2 where codigo = 'VIGIA';
update peca_catalogo set zona = 10, seq = 3 where codigo = 'SPL';
update peca_catalogo set zona = 10, seq = 4 where codigo = 'PCH RR';
update peca_catalogo set zona = 10, seq = 5 where codigo = 'LANTERNA LH';
update peca_catalogo set zona = 10, seq = 6 where codigo = 'LANTERNA RH';
update peca_catalogo set zona = 11, seq = 1 where codigo = 'LAT RH';
update peca_catalogo set zona = 11, seq = 2 where codigo = 'RODA RR RH';
update peca_catalogo set zona = 11, seq = 3 where codigo = 'PORTINHOLA';
update peca_catalogo set zona = 12, seq = 1 where codigo = 'PT RR RH';
update peca_catalogo set zona = 14, seq = 1 where codigo = 'PT FR RH';
update peca_catalogo set zona = 14, seq = 2 where codigo = 'RETROVISOR RH';
update peca_catalogo set zona = 14, seq = 3 where codigo = 'SLR RH';
update peca_catalogo set zona = 16, seq = 1 where codigo = 'PRL RH';
update peca_catalogo set zona = 16, seq = 2 where codigo = 'RODA FR RH';
-- peças sem número definido: zona pela região e sequência na ordem de cadastro
update peca_catalogo set zona = case regiao when 'COFRE DO MOTOR' then 1 when 'PORTA-MALAS' then 9 when 'INTERIOR' then 5 else 2 end
 where codigo not in ('BATERIA','MOTOR','CHICOTE ELÉTRICO','RESERVATÓRIOS','PCH FR','CAPO','PARA-BRISA','TETO','FAROL LH','FAROL RH','PRL LH','RODA FR LH','PT FR LH','RETROVISOR LH','FORRO DE PORTA','SLR LH','PAINEL DE INSTRUMENTOS','VOLANTE','BANCO DIANTEIRO','CONSOLE CENTRAL','CARPETE','FORRO DE TETO','PT RR LH','BANCO TRASEIRO','LAT LH','RODA RR LH','CARPETE PORTA-MALAS','FORRO LATERAL PORTA-MALAS','ESTEPE','TPM','VIGIA','SPL','PCH RR','LANTERNA LH','LANTERNA RH','LAT RH','RODA RR RH','PORTINHOLA','PT RR RH','PT FR RH','RETROVISOR RH','SLR RH','PRL RH','RODA FR RH');
update peca_catalogo set ordem = zona * 100 + seq;
