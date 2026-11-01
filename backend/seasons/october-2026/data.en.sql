INSERT INTO villages VALUES (1,'Shadow Valley',1692),(2,'Grey Hollow',1745),(3,'Black Marsh',1803);

INSERT INTO houses VALUES
(1,'13 Raven Street',1,1701,1),
(2,'15 Raven Street',1,1755,0),
(3,'4 Lament Alley',1,1698,1),
(4,'1 Gallows Square',1,1720,0),
(5,'7 Mill Road',2,1760,1),
(6,'9 Mill Road',2,1801,0),
(7,'2 Souls Hill',2,1749,1),
(8,'3 Rotten Pier',3,1810,0),
(9,'1 Willow Island',3,1805,1),
(10,'21 Fog Street',3,1850,0),
(11,'Abandoned Lighthouse',3,1820,1);

INSERT INTO villagers VALUES
(1,'Count Dracula','vampire',812,1,NULL,98),
(2,'Lady Morgana','witch',340,3,NULL,91),
(3,'Elías Grimm','human',67,2,NULL,12),
(4,'Mina Harker','vampire',156,1,1,70),
(5,'Lucía Westen','vampire',149,4,1,64),
(6,'Renfield','human',52,NULL,NULL,8),
(7,'Baron Sanguino','vampire',410,5,4,81),
(8,'Ofelia Llanto','ghost',233,3,NULL,55),
(9,'Brother Crispín','ghost',301,7,NULL,47),
(10,'La Llorona','ghost',489,9,NULL,88),
(11,'Agatha Ruda','witch',177,5,NULL,73),
(12,'Tomás Cardo','human',34,6,NULL,15),
(13,'Inés Cardo','human',31,6,NULL,18),
(14,'Clay Golem','golem',120,8,NULL,76),
(15,'Silas Mortaja','vampire',88,8,7,59),
(16,'Nadia Bruma','vampire',41,9,15,44),
(17,'Old Ezequiel','human',91,7,NULL,21),
(18,'Bruno the Wolf','werewolf',45,2,NULL,69),
(19,'Greta Sauce','witch',203,9,NULL,62),
(20,'Little Tim','ghost',140,NULL,NULL,30),
(21,'Dalia Negra','vampire',63,4,5,52);

INSERT INTO sightings VALUES
(1,2,'2026-10-01','Hollow Woods'),
(2,1,'2026-10-02','Castle'),
(3,2,'2026-10-04','Cemetery'),
(4,18,'2026-10-06','Mill'),
(5,2,'2026-10-09','Mill'),
(6,10,'2026-10-12','River'),
(7,2,'2026-10-13','Cemetery'),
(8,18,'2026-10-13','Cemetery'),
(9,3,'2026-10-13','Cemetery'),
(10,7,'2026-10-13','Cemetery'),
(11,20,'2026-10-13','Cemetery'),
(12,11,'2026-10-13','Cemetery'),
(13,1,'2026-10-13','Church'),
(14,14,'2026-10-13','Pier'),
(15,7,'2026-10-14','Mill'),
(16,10,'2026-10-14','Cemetery'),
(17,2,'2026-10-20','Hollow Woods'),
(18,16,'2026-10-21','Lighthouse');

INSERT INTO potions VALUES
(1,'Elixir of Eternal Night',9),(2,'Draught of Oblivion',5),(3,'Shadow Tonic',3),
(4,'Metamorphosis Potion',8),(5,'Sleep Philter',2),(6,'Soul Broth',6),(7,'Cursed Holy Water',1);

INSERT INTO ingredients VALUES
(1,'Newt eye','common'),(2,'Mandrake','rare'),(3,'Bone dust','common'),
(4,'Mermaid tear','legendary'),(5,'Raven feather','common'),(6,'Dragon blood','legendary'),
(7,'Belladonna root','rare');

INSERT INTO recipes VALUES
(1,4,1),(1,6,2),(1,2,3),
(2,7,2),(2,5,1),
(3,3,4),(3,1,2),
(4,6,1),(4,2,2),(4,5,3),
(5,1,1),(5,5,1),
(6,2,1),(6,3,2),(6,4,1);

INSERT INTO passages VALUES
(1,3),(3,4),(4,1),(3,7),(7,5),(1,2),(2,7),(5,9),(9,11),(6,8),(8,6);
