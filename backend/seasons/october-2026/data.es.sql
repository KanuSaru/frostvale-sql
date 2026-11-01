INSERT INTO aldeas VALUES (1,'Valle Sombrío',1692),(2,'Hondonada Gris',1745),(3,'Ciénaga Negra',1803);

INSERT INTO casas VALUES
(1,'Calle del Cuervo 13',1,1701,1),
(2,'Calle del Cuervo 15',1,1755,0),
(3,'Callejón de los Lamentos 4',1,1698,1),
(4,'Plaza de la Horca 1',1,1720,0),
(5,'Camino del Molino 7',2,1760,1),
(6,'Camino del Molino 9',2,1801,0),
(7,'Cerro de las Ánimas 2',2,1749,1),
(8,'Muelle Podrido 3',3,1810,0),
(9,'Isla del Sauce 1',3,1805,1),
(10,'Calle de la Niebla 21',3,1850,0),
(11,'Faro Abandonado',3,1820,1);

INSERT INTO habitantes VALUES
(1,'Conde Drácula','vampiro',812,1,NULL,98),
(2,'Lady Morgana','bruja',340,3,NULL,91),
(3,'Elías Grimm','humano',67,2,NULL,12),
(4,'Mina Harker','vampiro',156,1,1,70),
(5,'Lucía Westen','vampiro',149,4,1,64),
(6,'Renfield','humano',52,NULL,NULL,8),
(7,'Barón Sanguino','vampiro',410,5,4,81),
(8,'Ofelia Llanto','fantasma',233,3,NULL,55),
(9,'Hermano Crispín','fantasma',301,7,NULL,47),
(10,'La Llorona','fantasma',489,9,NULL,88),
(11,'Agatha Ruda','bruja',177,5,NULL,73),
(12,'Tomás Cardo','humano',34,6,NULL,15),
(13,'Inés Cardo','humano',31,6,NULL,18),
(14,'Gólem de Barro','gólem',120,8,NULL,76),
(15,'Silas Mortaja','vampiro',88,8,7,59),
(16,'Nadia Bruma','vampiro',41,9,15,44),
(17,'Viejo Ezequiel','humano',91,7,NULL,21),
(18,'Bruno el Lobo','hombre lobo',45,2,NULL,69),
(19,'Greta Sauce','bruja',203,9,NULL,62),
(20,'Pequeño Tim','fantasma',140,NULL,NULL,30),
(21,'Dalia Negra','vampiro',63,4,5,52);

INSERT INTO avistamientos VALUES
(1,2,'2026-10-01','Bosque Hueco'),
(2,1,'2026-10-02','Castillo'),
(3,2,'2026-10-04','Cementerio'),
(4,18,'2026-10-06','Molino'),
(5,2,'2026-10-09','Molino'),
(6,10,'2026-10-12','Río'),
(7,2,'2026-10-13','Cementerio'),
(8,18,'2026-10-13','Cementerio'),
(9,3,'2026-10-13','Cementerio'),
(10,7,'2026-10-13','Cementerio'),
(11,20,'2026-10-13','Cementerio'),
(12,11,'2026-10-13','Cementerio'),
(13,1,'2026-10-13','Iglesia'),
(14,14,'2026-10-13','Muelle'),
(15,7,'2026-10-14','Molino'),
(16,10,'2026-10-14','Cementerio'),
(17,2,'2026-10-20','Bosque Hueco'),
(18,16,'2026-10-21','Faro');

INSERT INTO pociones VALUES
(1,'Elixir de la Noche Eterna',9),(2,'Brebaje del Olvido',5),(3,'Tónico de Sombras',3),
(4,'Poción de Metamorfosis',8),(5,'Filtro del Sueño',2),(6,'Caldo de Ánimas',6),(7,'Agua Bendita Maldita',1);

INSERT INTO ingredientes VALUES
(1,'Ojo de tritón','común'),(2,'Mandrágora','rara'),(3,'Polvo de hueso','común'),
(4,'Lágrima de sirena','legendaria'),(5,'Pluma de cuervo','común'),(6,'Sangre de dragón','legendaria'),
(7,'Raíz de belladona','rara');

INSERT INTO recetas VALUES
(1,4,1),(1,6,2),(1,2,3),
(2,7,2),(2,5,1),
(3,3,4),(3,1,2),
(4,6,1),(4,2,2),(4,5,3),
(5,1,1),(5,5,1),
(6,2,1),(6,3,2),(6,4,1);

INSERT INTO pasadizos VALUES
(1,3),(3,4),(4,1),(3,7),(7,5),(1,2),(2,7),(5,9),(9,11),(6,8),(8,6);
