"""Hard-sealed exact static compiler plan. No native execution, data, network or timing."""
import hashlib,importlib.util,json,os,re,shlex,shutil,stat,sys
from pathlib import Path
sys.dont_write_bytecode=True
PINS=json.loads("{\"branch\":\"validation/mandatory-count-sink-uniprot-expanded-compile-only-20270101\",\"parent\":\"c488ccf8c06819e51d739878225f368909c0ad56\",\"parent_tree\":\"109d22dd74be764bb604a05f738b98ec49ecacb1\",\"clean\":{\"leaves\":1491,\"dirs\":52,\"digest\":\"ec82b988c5b3ff2d6fb8fdb83573112d304935267d00469fcacb08a29b15b533\"},\"product\":{\"bytes\":181169,\"sha256\":\"3100cf28354c628c831369c98f863a9b3135bba4056aa81121f2e7997142457b\",\"git_blob\":\"4a44fafd4ab443d8f2afbe080c50e82d08902298\"},\"inputs\":{\"uniprot_count_expanded.cpp\":{\"bytes\":36147,\"sha256\":\"aa5aa1f50a1b0d53e53e644ca25e172035f4afd8f6c6623c908e9af73471cfbf\"},\"uniprot_count_expanded_receipts.py\":{\"bytes\":13432,\"sha256\":\"08e4b82483e240d90e57fad257972c3e2d1682c6b51cdc42b1a943ed7018daa1\"},\"uniprot_fixed_db_off_receipts.py\":{\"bytes\":4120,\"sha256\":\"8bdee867076398d2d807ab5fb957e223751dee5342875c8166a70ea7b6378f14\"},\"WORKLOAD.json\":{\"bytes\":7383,\"sha256\":\"f244d572ecdcea355ef1139f2e10e73ef14201a2569ccaf6e6aa0b44232c96e1\"},\"compiler_base.py\":{\"bytes\":9451,\"sha256\":\"5bd9539cdaeabb00ec5959f2ab57a5f59ebf62ff71d8505f92e2a3339c022c89\"},\"uniprot_static_section_witness.py\":{\"bytes\":4641,\"sha256\":\"68388ac228dc0bc1048d76b16449bced2b8f1c3ba46788e6269f6dbb3d2a69d7\"}},\"projection\":{\"bytes\":36048,\"sha256\":\"6cea4e3b8341cf93273a46baf15aaa5b404cffa5066746240fa43b2f2cd4ab26\",\"git_blob\":\"b9d6e8e1dcaf24d9f39ca758db65e18ff9462236\"},\"prior\":{\"broad_run\":53023326293,\"broad_job\":164181633556,\"broad_zip_sha256\":\"4663028fcefbabf276561628c099638c64cfb4e4da4e2ef20603c7a62f73f44a\",\"broad_raw_proof_sha256\":\"98e941696e93871ab60c138d75f2564bb21ec881e0488b38126dfd49e03b71bd\",\"broad_stock_proof_sha256\":\"e4c7aca1425e989e0927d90aa4ad58375702abab54e5f456cd54feb3a0462d0d\",\"old_actual_U1_target_only\":53017016129,\"historical_V5_HOLD\":{\"run\":52968652348,\"job\":163998930234,\"raw_proof_sha256\":\"63544c34b4742016e4b94f3b636dc10fc50db8b1604a374633896e1c3ea19f9b\",\"physical_proof_sha256\":\"7b21f7edb5425d17f1f2fdf82c0c2595b5288855662e560f2d7e056320a0ce0e\",\"decision\":\"HOLD_CONTROL_REGRESSION\",\"control_p99_plus_percent\":7.4568,\"control_p50_plus_percent\":5.0577},\"expanded_hard_v2_sha256\":\"8461b3582cfb93aadc8274a2fa5a4ce20b3f3effa7b746c967ef1b9c16767546\",\"expanded_review1_sha256\":\"d9954ed8491d5dcb02705b275f034cde46fae65ecba5a2f16835bca041a8b14a\",\"expanded_review2_sha256\":\"c0ba83d4fb18f26c6e41dc510d49d417e91a80aa4846fdfaecdab5d7ef5492af\"},\"roles\":{\"off\":{\"archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"objects\":{\"src/query/algebra.cpp\":{\"object\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"dep\":{\"bytes\":17901,\"sha256\":\"b380bf6b53a55dbbc666a55e4bdf9d933c0df9adb650992175b8cc42d7c387cb\"},\"receipt_sha256\":\"e12df429234b4ae62c1b810fa0cab8dfeddd8771dadb9e2b5539081a4dc8fe8d\"},\"src/query/execution.cpp\":{\"object\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"dep\":{\"bytes\":17361,\"sha256\":\"bbf5a1f68c2e48c98c4ce8ef06b1adbfe66054acd5d84fd15626eee76b7b12f3\"},\"receipt_sha256\":\"896d2022ac94b99098ec7a37b8fdf43350adab005207c8f828136d12a155172b\"},\"src/query/explore.cpp\":{\"object\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"dep\":{\"bytes\":14859,\"sha256\":\"595a034a7bb6581dae0f59750b6221502a58fe840b8ade89b0c18fbd0bb4eae5\"},\"receipt_sha256\":\"ecd5e02ffdf3c16edeebcf4898538451174234dbe291e53950789bfe24a73474\"},\"src/query/parallel/parallel_scan.cpp\":{\"object\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"dep\":{\"bytes\":14712,\"sha256\":\"89e2b2db5b1e7c764ef610ad07b6a69ab416239ca4524d36b28c7becc1c71b91\"},\"receipt_sha256\":\"36b1b54ba7e0917c70c32b4a18061a8a65f59ad9d5cb54a9a20e027098c52d8d\"},\"src/query/parallel/query_workers.cpp\":{\"object\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"dep\":{\"bytes\":14261,\"sha256\":\"817352c165f450db2f0685d17ab5e5429fc7917c48a4b2fdec867701c72877e5\"},\"receipt_sha256\":\"f4a7274db8d4c34a79554800c0eaa1ed41aae0849ab1146d9ed88796db3f6c11\"},\"src/rdf/digest.cpp\":{\"object\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"dep\":{\"bytes\":12930,\"sha256\":\"ee8c3bc4dd2cf1cc6039cc97ba0672d8a92bb243b2b8545c87353124c1c1567d\"},\"receipt_sha256\":\"a574747da26e1544b5c8b053097b435181259f74d88691f60308386a47c2c676\"},\"src/rdf/rdf_value.cpp\":{\"object\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"dep\":{\"bytes\":13980,\"sha256\":\"61b78b261f2b2ad5f5bf847e847e105ce0af286f1e96db4dfdc62811e77c0e2b\"},\"receipt_sha256\":\"5a15cceec90ac9712eaed38bf02b005f7f2e384b5cf94d905d1b294d16cc5ce3\"},\"src/rdf/regex.cpp\":{\"object\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"dep\":{\"bytes\":11773,\"sha256\":\"e3413c210f99e096ceb4bd581274f9475d94b068b04f81b96e3fe5d768dec3c2\"},\"receipt_sha256\":\"90c121f993493fc7345f86815b806423e4b052ff4f2b2de61baefb742dae9778\"},\"src/rdf/shacl.cpp\":{\"object\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"dep\":{\"bytes\":15284,\"sha256\":\"3f7c887beaa593ae3b7f9a542eac3c537efb624518dec630c47bc76f11f5451e\"},\"receipt_sha256\":\"d04e1cf7f57e1290093fd09ebcf9cbe854fad075e1ffe0a54580a8ce9be18d9c\"},\"src/retrieval/hybrid.cpp\":{\"object\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"dep\":{\"bytes\":14864,\"sha256\":\"1804924f3727de96bce9b133821dd728fc8ad36b5b77f6498fcd76d9faf535d9\"},\"receipt_sha256\":\"953f9315889c46e0fe8417242579ba49ab250924eda3356868860b42bb928e1b\"},\"src/retrieval/text.cpp\":{\"object\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"dep\":{\"bytes\":15956,\"sha256\":\"4ea8caa3e243bea8c6a9a2906720d1be9b90ca49a3a528f39e4bf239e4e9896d\"},\"receipt_sha256\":\"30f3f93ec29857df255ce607de28b2fc4a339dd77a193411b1512bf1006d8fd6\"},\"src/retrieval/vector.cpp\":{\"object\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"dep\":{\"bytes\":16236,\"sha256\":\"42a984800fcb734c257d4f892dbc28ba91ec3a8823f612272a4b1935e5f92ed2\"},\"receipt_sha256\":\"803f41d6ba75f40b9a2e9c7b569d6322a99119ec87ec4a3bad97bac2035e858b\"},\"src/sparql/sparql_update.cpp\":{\"object\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"dep\":{\"bytes\":15639,\"sha256\":\"e28b71b0231f72e9120220c48b984a9cdcd8f3bc4a7b4ab7f0c38578499b33bf\"},\"receipt_sha256\":\"9bcc7ccc399f197970fec5e5812c5d514ed49461c3c34f1da8daeaca679ad29b\"},\"src/sparql/syntax.cpp\":{\"object\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"dep\":{\"bytes\":14657,\"sha256\":\"4ad3196809f77c8d93918fa05d2ed1c09e2fcc1cbdf1f198900adc921b283d4f\"},\"receipt_sha256\":\"edb89ab215f96f33e22571a85989cab276e4669de2b5618300384ed2aab75f1d\"},\"src/storage/dataset_backup.cpp\":{\"object\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"dep\":{\"bytes\":14885,\"sha256\":\"f4da7e74fb9b86fca7dc924c1bc2f227dc0e2eb8698117e63a6b01ffe27a632a\"},\"receipt_sha256\":\"6b116c5f6fbedab2713859d8df3c38a0070de4c7b17ad89caba636b86cee1a5f\"},\"src/storage/dataset_vacuum.cpp\":{\"object\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"dep\":{\"bytes\":16087,\"sha256\":\"77e1b7e84f7dc32b98e6781b8d10ed1b5a20c321aa4b412b3b0821d84e5c575b\"},\"receipt_sha256\":\"2095cbd3df1ccaa793bf95a6d9ae2ecafb679ec38faf3ca7501e128927ece918\"},\"src/storage/scan.cpp\":{\"object\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"dep\":{\"bytes\":14646,\"sha256\":\"b077e9946f04d91e1e649ee0305815dec62b7b842ac1e6b15fdbd5a366e513e2\"},\"receipt_sha256\":\"9404720ec2d534a15afe60e669d1a985e1ebe1c4222c42aa1008145ec0bc63c3\"},\"src/storage/snapshot.cpp\":{\"object\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"dep\":{\"bytes\":20063,\"sha256\":\"ba4a7c1651d60a53db31d5058c9063a4c1d0df0fddba1d6c398b10c2a321257f\"},\"receipt_sha256\":\"058aa32d86c918b4c253eee2f8a13ef94ed9ca68b30d76b0decbc46ef91a559b\"},\"src/storage/storage.cpp\":{\"object\":{\"bytes\":152048,\"sha256\":\"025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3\"},\"dep\":{\"bytes\":16027,\"sha256\":\"29c1b0b1f03a9c30cb5086b3cc7e4aaca1979cba6aca4ccb7b9b2272396aee9e\"},\"receipt_sha256\":\"a3a173038847f4bf815f3b88249fe002d71243126fe99d0c15335c8dc538145f\"},\"src/storage/wal_changes.cpp\":{\"object\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"dep\":{\"bytes\":14014,\"sha256\":\"5ed1ab43749b0d1c378bc5a47328c1ea845a9cfe36ee9b2943774eaaac19eaaa\"},\"receipt_sha256\":\"1d1876e96b60c3e95c8e7e4abd48e946827327a3a740fc86635fdc63aed2ee43\"},\"src/storage/wal_dictionary.cpp\":{\"object\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"},\"dep\":{\"bytes\":14354,\"sha256\":\"e8df4865a9f377dafdc4bf2d542b82387c1b54b8c82cc2b8448924b4c901844c\"},\"receipt_sha256\":\"4e4ff7693458e88a65e745cecbcab90a4257d0f795f2d6a9c42afdcb9e70960a\"}}},\"on\":{\"archive\":{\"bytes\":5395914,\"sha256\":\"c57852256abd67fedb28d48342eba78d51f68dc174ab2f518c375069b162f901\"},\"objects\":{\"src/query/algebra.cpp\":{\"object\":{\"bytes\":795856,\"sha256\":\"6365479b07a4c838369eabb2dcbbb9ffb8ac8d40c9fe7813713ddbaa03ac2dcc\"},\"dep\":{\"bytes\":17901,\"sha256\":\"b380bf6b53a55dbbc666a55e4bdf9d933c0df9adb650992175b8cc42d7c387cb\"},\"receipt_sha256\":\"e12df429234b4ae62c1b810fa0cab8dfeddd8771dadb9e2b5539081a4dc8fe8d\"},\"src/query/execution.cpp\":{\"object\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"dep\":{\"bytes\":17361,\"sha256\":\"bbf5a1f68c2e48c98c4ce8ef06b1adbfe66054acd5d84fd15626eee76b7b12f3\"},\"receipt_sha256\":\"896d2022ac94b99098ec7a37b8fdf43350adab005207c8f828136d12a155172b\"},\"src/query/explore.cpp\":{\"object\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"dep\":{\"bytes\":14859,\"sha256\":\"595a034a7bb6581dae0f59750b6221502a58fe840b8ade89b0c18fbd0bb4eae5\"},\"receipt_sha256\":\"ecd5e02ffdf3c16edeebcf4898538451174234dbe291e53950789bfe24a73474\"},\"src/query/parallel/parallel_scan.cpp\":{\"object\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"dep\":{\"bytes\":14712,\"sha256\":\"89e2b2db5b1e7c764ef610ad07b6a69ab416239ca4524d36b28c7becc1c71b91\"},\"receipt_sha256\":\"36b1b54ba7e0917c70c32b4a18061a8a65f59ad9d5cb54a9a20e027098c52d8d\"},\"src/query/parallel/query_workers.cpp\":{\"object\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"dep\":{\"bytes\":14261,\"sha256\":\"817352c165f450db2f0685d17ab5e5429fc7917c48a4b2fdec867701c72877e5\"},\"receipt_sha256\":\"f4a7274db8d4c34a79554800c0eaa1ed41aae0849ab1146d9ed88796db3f6c11\"},\"src/rdf/digest.cpp\":{\"object\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"dep\":{\"bytes\":12930,\"sha256\":\"ee8c3bc4dd2cf1cc6039cc97ba0672d8a92bb243b2b8545c87353124c1c1567d\"},\"receipt_sha256\":\"a574747da26e1544b5c8b053097b435181259f74d88691f60308386a47c2c676\"},\"src/rdf/rdf_value.cpp\":{\"object\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"dep\":{\"bytes\":13980,\"sha256\":\"61b78b261f2b2ad5f5bf847e847e105ce0af286f1e96db4dfdc62811e77c0e2b\"},\"receipt_sha256\":\"5a15cceec90ac9712eaed38bf02b005f7f2e384b5cf94d905d1b294d16cc5ce3\"},\"src/rdf/regex.cpp\":{\"object\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"dep\":{\"bytes\":11773,\"sha256\":\"e3413c210f99e096ceb4bd581274f9475d94b068b04f81b96e3fe5d768dec3c2\"},\"receipt_sha256\":\"90c121f993493fc7345f86815b806423e4b052ff4f2b2de61baefb742dae9778\"},\"src/rdf/shacl.cpp\":{\"object\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"dep\":{\"bytes\":15284,\"sha256\":\"3f7c887beaa593ae3b7f9a542eac3c537efb624518dec630c47bc76f11f5451e\"},\"receipt_sha256\":\"d04e1cf7f57e1290093fd09ebcf9cbe854fad075e1ffe0a54580a8ce9be18d9c\"},\"src/retrieval/hybrid.cpp\":{\"object\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"dep\":{\"bytes\":14864,\"sha256\":\"1804924f3727de96bce9b133821dd728fc8ad36b5b77f6498fcd76d9faf535d9\"},\"receipt_sha256\":\"953f9315889c46e0fe8417242579ba49ab250924eda3356868860b42bb928e1b\"},\"src/retrieval/text.cpp\":{\"object\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"dep\":{\"bytes\":15956,\"sha256\":\"4ea8caa3e243bea8c6a9a2906720d1be9b90ca49a3a528f39e4bf239e4e9896d\"},\"receipt_sha256\":\"30f3f93ec29857df255ce607de28b2fc4a339dd77a193411b1512bf1006d8fd6\"},\"src/retrieval/vector.cpp\":{\"object\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"dep\":{\"bytes\":16236,\"sha256\":\"42a984800fcb734c257d4f892dbc28ba91ec3a8823f612272a4b1935e5f92ed2\"},\"receipt_sha256\":\"803f41d6ba75f40b9a2e9c7b569d6322a99119ec87ec4a3bad97bac2035e858b\"},\"src/sparql/sparql_update.cpp\":{\"object\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"dep\":{\"bytes\":15639,\"sha256\":\"e28b71b0231f72e9120220c48b984a9cdcd8f3bc4a7b4ab7f0c38578499b33bf\"},\"receipt_sha256\":\"9bcc7ccc399f197970fec5e5812c5d514ed49461c3c34f1da8daeaca679ad29b\"},\"src/sparql/syntax.cpp\":{\"object\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"dep\":{\"bytes\":14657,\"sha256\":\"4ad3196809f77c8d93918fa05d2ed1c09e2fcc1cbdf1f198900adc921b283d4f\"},\"receipt_sha256\":\"edb89ab215f96f33e22571a85989cab276e4669de2b5618300384ed2aab75f1d\"},\"src/storage/dataset_backup.cpp\":{\"object\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"dep\":{\"bytes\":14885,\"sha256\":\"f4da7e74fb9b86fca7dc924c1bc2f227dc0e2eb8698117e63a6b01ffe27a632a\"},\"receipt_sha256\":\"6b116c5f6fbedab2713859d8df3c38a0070de4c7b17ad89caba636b86cee1a5f\"},\"src/storage/dataset_vacuum.cpp\":{\"object\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"dep\":{\"bytes\":16087,\"sha256\":\"77e1b7e84f7dc32b98e6781b8d10ed1b5a20c321aa4b412b3b0821d84e5c575b\"},\"receipt_sha256\":\"2095cbd3df1ccaa793bf95a6d9ae2ecafb679ec38faf3ca7501e128927ece918\"},\"src/storage/scan.cpp\":{\"object\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"dep\":{\"bytes\":14646,\"sha256\":\"b077e9946f04d91e1e649ee0305815dec62b7b842ac1e6b15fdbd5a366e513e2\"},\"receipt_sha256\":\"9404720ec2d534a15afe60e669d1a985e1ebe1c4222c42aa1008145ec0bc63c3\"},\"src/storage/snapshot.cpp\":{\"object\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"dep\":{\"bytes\":20063,\"sha256\":\"ba4a7c1651d60a53db31d5058c9063a4c1d0df0fddba1d6c398b10c2a321257f\"},\"receipt_sha256\":\"058aa32d86c918b4c253eee2f8a13ef94ed9ca68b30d76b0decbc46ef91a559b\"},\"src/storage/storage.cpp\":{\"object\":{\"bytes\":152048,\"sha256\":\"025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3\"},\"dep\":{\"bytes\":16027,\"sha256\":\"29c1b0b1f03a9c30cb5086b3cc7e4aaca1979cba6aca4ccb7b9b2272396aee9e\"},\"receipt_sha256\":\"a3a173038847f4bf815f3b88249fe002d71243126fe99d0c15335c8dc538145f\"},\"src/storage/wal_changes.cpp\":{\"object\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"dep\":{\"bytes\":14014,\"sha256\":\"5ed1ab43749b0d1c378bc5a47328c1ea845a9cfe36ee9b2943774eaaac19eaaa\"},\"receipt_sha256\":\"1d1876e96b60c3e95c8e7e4abd48e946827327a3a740fc86635fdc63aed2ee43\"},\"src/storage/wal_dictionary.cpp\":{\"object\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"},\"dep\":{\"bytes\":14354,\"sha256\":\"e8df4865a9f377dafdc4bf2d542b82387c1b54b8c82cc2b8448924b4c901844c\"},\"receipt_sha256\":\"4e4ff7693458e88a65e745cecbcab90a4257d0f795f2d6a9c42afdcb9e70960a\"}}}},\"nm\":\"2d9ac0fb1f41351fcb82b6b50ed16fd1ff96cc75fca505f89691eafec3548784\",\"profile\":\"_ZNK9triplebit5Store7profileERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaIS9_EEEEmSt10stop_token\"}")
ROOT='.github/benchmarks/mandatory-count-sink-uniprot-expanded'
SELF=ROOT+'/compile_only.py'
HARD_LINE=b'#error "HARD HOLD: expanded UniProt COUNT runtime requires independent review and exact authority"\n'
MEMBER=16777216;TOTAL=33554432;LOG=2000000
MACRO='TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK'
NM='/usr/bin/x86_64-linux-gnu-nm'

def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {'bytes':len(b),'sha256':sha(b)}
def digest(obj):return sha(json.dumps(obj,sort_keys=True,separators=(',',':')).encode())
def bounded(path,cap=MEMBER):
    st=path.lstat();need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=cap,'bounded ordinary file')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and (a.st_dev,a.st_ino,a.st_size)==(st.st_dev,st.st_ino,st.st_size),'exact inode')
        with os.fdopen(fd,'rb',closefd=False) as f:b=f.read(a.st_size+1)
        after=os.fstat(fd);need(len(b)==a.st_size and (after.st_mtime_ns,after.st_size)==(a.st_mtime_ns,a.st_size),'exact bounded immutable receipt')
        return b
    finally:os.close(fd)
def exact(path,p):
    b=bounded(path);need(pin(b)=={k:p[k] for k in ('bytes','sha256')},'exact fixed bytes '+str(path));return b
def projection(raw):
    need(pin(raw)==PINS['inputs']['uniprot_count_expanded.cpp'] and raw.count(HARD_LINE)==1,'exact hard source and one deny line')
    out=raw.replace(HARD_LINE,b'')
    need(pin(out)=={k:PINS['projection'][k] for k in ('bytes','sha256')},'exact only-line projection')
    return out
def load_exact(path,p):
    exact(path,p);spec=importlib.util.spec_from_file_location(path.stem,path)
    need(spec is not None and spec.loader is not None,'exact reviewed module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def strict_event_json(raw):
    need(type(raw) is bytes and 0<len(raw)<=LOG,'bounded raw event JSON')
    def pairs(items):
        out={}
        for key,value in items:
            need(key not in out,'duplicate raw event JSON key');out[key]=value
        return out
    def bad(_):raise ValueError('nonfinite raw event JSON')
    def finite_float(token):
        value=float(token)
        need(value==value and value not in (float('inf'),float('-inf')),'finite raw event JSON number')
        return value
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite_float)

def created(event,head):
    need(isinstance(event,dict) and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False and event.get('before')=='0'*40 and event.get('after')==head and re.fullmatch(r'[0-9a-f]{40}',head) is not None and head!='0'*40 and event.get('ref')=='refs/heads/'+PINS['branch'],'strict created push only')
def launch_authority():
    head=os.environ.get('GITHUB_SHA','')
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_JOB')=='compile','exact dedicated compiler-only first ref')
    created(strict_event_json(bounded(Path(os.environ['GITHUB_EVENT_PATH']),LOG)),head)
def check_source(m,repo):
    head=m.git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('RUNNER_OS')=='Linux','exact dedicated first ref')
    created(strict_event_json(bounded(Path(os.environ['GITHUB_EVENT_PATH']),LOG)),head)
    need(m.git(repo,'show','-s','--format=%P','HEAD').decode().strip()==PINS['parent'] and m.git(repo,'rev-parse','HEAD^^{tree}').decode().strip()==PINS['parent_tree'],'sole exact reviewed parent')
    changed=m.git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    # Final candidate separately reviewed: only workflow added; inherited ordinary workflows unchanged.
    allowed={'M\tsrc/query/algebra.cpp','A\t'+SELF,'A\t.github/workflows/mandatory-count-sink-uniprot-expanded-compile-only.yml'}|{'A\t'+ROOT+'/'+n for n in PINS['inputs']}
    need(set(changed)==allowed and len(changed)==len(allowed) and m.git(repo,'status','--porcelain')==b'' and m.git(repo,'diff','--check','HEAD^','HEAD')==b'','exact final compiler source scope')
    for n,p in PINS['inputs'].items():exact(repo/ROOT/n,p)
    exact(repo/'src/query/algebra.cpp',PINS['product'])
    return head

def tool_check(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS,NM:PINS['nm']}.items():
        need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact matching tool/library '+path)
def stage_clean(m,repo,work):
    src=work/'source'
    expected,dirs=m.inventory(m.git(repo,'ls-tree','-r','-z',PINS['parent']))
    m.stage(repo,PINS['parent'],src,expected,dirs)
    product=exact(repo/'src/query/algebra.cpp',PINS['product'])
    need(m.blob(product)==PINS['product']['git_blob'],'exact clean product Git object')
    (src/'src/query/algebra.cpp').write_bytes(product)
    expected['src/query/algebra.cpp']=PINS['product']['git_blob']
    need(m.source_check(src,expected,dirs)==PINS['clean'],'clean product-only stage')
    return src,expected,dirs
def core(m,repo,work,target,role,mode):
    need(type(mode) is int and (role,mode) in (('off',0),('on',1)),'exact fixed role macro')
    p=PINS['roles'][role];src,expected,dirs=stage_clean(m,repo,work)
    build=work/'build';build.mkdir();recipes=[];log=target/'compiler.log';objects={}
    for source in m.CORE:
        obj=build/(Path(source).name+'.o');dep=Path(str(obj)+'.d')
        cmd=[m.GXX,'-I'+str(src/'include'),'-I'+str(src/'src'),'-D'+MACRO+'='+str(mode),'-O3','-DNDEBUG','-std=c++20','-MD','-MF',str(dep),'-c',str(src/source),'-o',str(obj)]
        m.record_compile(cmd,build,log,recipes)
        de=m.dependencies(dep,obj,src,expected,src/source,work)
        witness={'object':pin(m.read(obj)),'dep':pin(m.read(dep,LOG)),'receipt_sha256':digest(de)}
        need(witness==p['objects'][source],'exact all prior actual core object and dependencies '+source)
        objects[source]={'file':obj.name,**witness,'dependencies':de}
        (target/dep.name).write_bytes(m.read(dep,LOG))
    names=[build/objects[q]['file'] for q in m.CORE];archive=build/'libtriplebit_core.a'
    m.record_compile([m.AR,'qc',str(archive),*[str(q) for q in names]],build,log,recipes)
    m.record_compile([m.RANLIB,str(archive)],build,log,recipes)
    need(m.command([m.AR,'t',archive],build).decode('ascii').splitlines()==[q.name for q in names] and len(names)==21,'exact archive membership')
    for q in names:need(m.command([m.AR,'p',archive,q.name],build)==m.read(q),'exact raw archive member')
    need(pin(m.read(archive))==p['archive'] and m.source_check(src,expected,dirs)==PINS['clean'] and len(recipes)==23,'exact prior clean core and unchanged source')
    (target/archive.name).write_bytes(m.read(archive))
    record={'mode':mode,'source':PINS['clean'],'objects':objects,'archive':p['archive'],'recipes':recipes}
    (target/'role.json').write_text(json.dumps(record,sort_keys=True,separators=(',',':'))+'\n')
    shutil.rmtree(build);shutil.rmtree(src)
def helper_deps(m,dep,obj,src,helper):
    raw=m.read(dep,LOG);lhs,rhs=raw.decode('utf-8','strict').replace('\\\n',' ').split(':',1)
    need(shlex.split(lhs)==[str(obj)],'exact common dependency object')
    paths=[Path(q).resolve(strict=True) for q in shlex.split(rhs)]
    need(len(paths)==len(set(paths)) and helper in paths and len(paths)<=1024,'bounded unique common dependencies')
    repo={str(q.relative_to(src)):m.blob(m.read(q,empty=True)) for q in paths if q.is_relative_to(src)}
    need(repo=={'include/triplebit.hpp':'9356be6b7a1e97e1f7d1a83572253cb3c1820241'},'exact public header only')
    system=[q for q in paths if q!=helper and not q.is_relative_to(src)]
    need(all(str(q).startswith(('/usr/include/','/usr/lib/')) for q in system),'fixed ordinary system roots')
    return {'paths':[str(q) for q in paths],'repository':repo,'system':{str(q):sha(m.read(q,empty=True)) for q in system},'dependency_sha256':sha(raw)}
def common_and_link(m,repo,work,out):
    src,expected,dirs=stage_clean(m,repo,work);build=work/'build';build.mkdir()
    helper_dir=work/'helper';helper_dir.mkdir();helper=helper_dir/'uniprot_count_expanded.cpp'
    helper.write_bytes(projection(exact(repo/ROOT/helper.name,PINS['inputs'][helper.name])))
    obj=build/'common.o';dep=build/'common.d';su=build/'common.su';archive=build/'libtriplebit_core.a';exe=build/'uniprot-count-expanded'
    common=out/'common';common.mkdir();recipes=[]
    hcmd=[m.GXX,'-O3','-DNDEBUG','-std=c++20','-fPIE','-fstack-protector-strong','-D_FORTIFY_SOURCE=2','-fstack-usage','-I'+str(src/'include'),'-MD','-MF',str(dep),'-c',str(helper),'-o',str(obj)]
    m.record_compile(hcmd,build,common/'helper-build.log',recipes)
    hp=pin(m.read(obj));stack=m.read(su,LOG);need(stack and b'\0' not in stack,'bounded raw stack witness')
    d=helper_deps(m,dep,obj,src,helper)
    nm=m.command([NM,'-u','--format=posix',obj],build)
    need(0<len(nm)<=LOG and sum(line.startswith(PINS['profile'].encode()+b' U') for line in nm.splitlines())==1,'one exact profile reference')
    section=load_exact(repo/ROOT/'uniprot_static_section_witness.py',PINS['inputs']['uniprot_static_section_witness.py'])
    sec=json.dumps(section.verify(m.read(obj)),sort_keys=True,separators=(',',':'))+'\n';need(0<len(sec.encode())<=LOG,'bounded actual common section witness')
    for q in (obj,dep,su):(common/q.name).write_bytes(m.read(q))
    (common/'helper-nm.txt').write_bytes(nm);(common/'section.json').write_text(sec)
    (common/'helper-dependencies.json').write_text(json.dumps(d,sort_keys=True,separators=(',',':'))+'\n')
    records={}
    for role in ('off','on'):
        target=out/role;need(not archive.exists() and not exe.exists(),'same fresh link paths')
        archive.write_bytes(exact(target/archive.name,PINS['roles'][role]['archive']))
        cmd=[m.GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*m.LIBS];linked=[]
        m.record_compile(cmd,build,target/'count-link.log',linked)
        need(linked==[cmd] and recipes==[hcmd] and pin(m.read(obj))==hp and pin(m.read(archive))==PINS['roles'][role]['archive'],'same common object and exact raw core')
        ep,headers,dynamic,needed=m.elf(exe,build)
        need(needed==['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6'],'exact linked dynamic names')
        symbols=m.command([NM,'--defined-only','--format=posix',exe],build)
        need(0<len(symbols)<=LOG and sum(line.startswith(PINS['profile'].encode()+b' T ') for line in symbols.splitlines())==1,'one exact defined profile')
        (target/exe.name).write_bytes(m.read(exe));(target/'count-elf-headers.txt').write_text(headers);(target/'count-elf-dynamic.txt').write_text(dynamic);(target/'count-nm.txt').write_bytes(symbols)
        records[role]={'archive':PINS['roles'][role]['archive'],'binary':ep,'helper':hp,'link':cmd,'needed':needed,'profile_defined_once':True}
        archive.unlink();exe.unlink()
    need(records['off']['binary']!=records['on']['binary'] and records['off']['link']==records['on']['link'] and m.source_check(src,expected,dirs)==PINS['clean'] and pin(m.read(helper))=={k:PINS['projection'][k] for k in ('bytes','sha256')},'exact same helper, distinct role ELF, clean stage')
    shutil.rmtree(work)
    return {'common':hp,'compile':hcmd,'source':PINS['clean'],'roles':records,'same_helper_once':True,'schema':'TBCNT003','executed':False}

def gate(m,out,checksummed):
    leaves,dirs=m.walk(out,MEMBER)
    role={'compiler.log','libtriplebit_core.a','role.json','count-link.log','uniprot-count-expanded','count-elf-headers.txt','count-elf-dynamic.txt','count-nm.txt'}|{Path(p).name+'.o.d' for p in m.CORE}
    common={'common.o','common.d','common.su','helper-nm.txt','section.json','helper-dependencies.json','helper-build.log'}
    allowed={'manifest.json'}|{r+'/'+n for r in ('off','on') for n in role}|{'common/'+n for n in common}
    if checksummed:allowed.add('SHA256SUMS')
    need(dirs=={'off','on','common'} and set(leaves)==allowed and len(leaves)==(67 if checksummed else 66) and sum(v[1] for v in leaves.values())<=TOTAL,'exact closed static raw manifest')
    for n,v in leaves.items():need(0<v[1]<=(LOG if n.endswith(('.log','.json','.txt','.d','.su')) or n=='SHA256SUMS' else MEMBER),'bounded each static raw')
    expected=''.join(sha(m.read(v[0]))+'  '+p+'\n' for p,v in sorted(leaves.items()) if p!='SHA256SUMS')
    if checksummed:need(m.read(leaves['SHA256SUMS'][0],LOG)==expected.encode(),'exact raw checksum inventory')
    return expected
def main():
    launch_authority()
    repo=Path.cwd().resolve();m=load_exact(repo/ROOT/'compiler_base.py',PINS['inputs']['compiler_base.py']);head=check_source(m,repo);tool_check(m)
    runner=Path(os.environ['RUNNER_TEMP']).resolve(strict=True);need(str(runner)=='/home/runner/work/_temp','actual prior deterministic core path')
    work=runner/'mandatory-broad-work';helper_work=runner/'mandatory-expanded-compile-work';out=runner/'mandatory-expanded-static'
    need(not any(q.exists() for q in (work,helper_work,out)),'fresh exact compiler-only scopes')
    for q in (work,helper_work,out):q.mkdir(mode=0o700)
    for role,mode in (('off',0),('on',1)):
        target=out/role;target.mkdir();core(m,repo,work,target,role,mode)
    shutil.rmtree(work);helper=common_and_link(m,repo,helper_work,out)
    tool_check(m);need(check_source(m,repo)==head,'unchanged full source post')
    receipt={'kind':'mandatory-expanded-compile-only','head':head,'parent':PINS['parent'],'pins':PINS,'helper':helper,'real_data_used':False,'native':False,'timing':False,'performance_claim':False}
    (out/'manifest.json').write_text(json.dumps(receipt,sort_keys=True,separators=(',',':'))+'\n')
    (out/'SHA256SUMS').write_text(gate(m,out,False));gate(m,out,True)
def standalone_gate(path):
    launch_authority()
    repo=Path.cwd().resolve();m=load_exact(repo/ROOT/'compiler_base.py',PINS['inputs']['compiler_base.py']);check_source(m,repo)
    need(path.resolve(strict=True)==Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'mandatory-expanded-static','exact own artifact scope')
    gate(m,path,True)

def selftest():
    head='1'*40;event={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+PINS['branch']};created(event,head)
    for k,v in [('created',False),('created',1),('deleted',True),('deleted',0),('deleted','false'),('deleted',None),('forced',True),('forced',0),('forced','false'),('forced',None),('before','2'*40),('after','3'*40),('ref','refs/heads/main')]:
        try:created({**event,k:v},head)
        except ValueError:pass
        else:raise AssertionError('bad created event accepted')
    for k in event:
        try:created({a:b for a,b in event.items() if a!=k},head)
        except ValueError:pass
        else:raise AssertionError('missing event accepted')
    a,b=(PINS['roles'][r] for r in ('off','on'))
    need(len(a['objects'])==len(b['objects'])==21 and set(a['objects'])==set(b['objects']) and a['archive']!=b['archive'],'exact dual raw roles')
    need([k for k in a['objects'] if a['objects'][k]['object']!=b['objects'][k]['object']]==['src/query/algebra.cpp'],'only algebra object differs')
    print('pure event and role models only; no generated executable, data or timing')
if __name__=='__main__':
    if sys.argv[1:]==['--selftest']:selftest()
    elif sys.argv[1:]==[]:main()
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':standalone_gate(Path(sys.argv[2]))
    else:raise SystemExit(78)
