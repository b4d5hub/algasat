from django.conf import settings
from django.utils import translation

from billing.services import active_plan


COPY = {
    key: (fr, ar)
    for key, fr, ar in (line.split("|", 2) for line in """
co.tag|AlgaSat · Observation par satellite|AlgaSat · الرصد عبر الأقمار الصناعية
co.title|Connaître et surveiller vos eaux côtières.|تعرّف على مياهك الساحلية وراقبها.
co.intro|Explorez l’histoire d’un site ou recevez des alertes quand l’eau change.|استكشف تاريخ موقع أو تلقّ تنبيهات عند تغيّر المياه.
co.report|Connaître une zone|التعرّف على منطقة
co.monitor|Surveiller une zone|مراقبة منطقة
co.need|De quoi avez-vous besoin ?|ماذا تحتاج؟
co.once|Rapport ponctuel|تقرير عند الطلب
co.subscribe|Abonnement|اشتراك
co.history|Avant de lancer un projet, découvrez comment l’eau a évolué au fil des saisons et des années.|قبل إطلاق مشروعك، اكتشف كيف تغيّرت المياه عبر الفصول والسنوات.
co.alert|Suivez votre site au quotidien et recevez une alerte en cas de changement inhabituel.|تابع موقعك يوميًا وتلقّ تنبيهًا عند حدوث تغيّر غير معتاد.
co.ask|Demander un rapport|طلب تقرير
co.plans|Voir les offres|عرض الباقات
co.where|Quelle zone vous intéresse ?|ما المنطقة التي تهمك؟
co.choice|Votre besoin|احتياجك
co.size|Taille de la zone|حجم المنطقة
co.next|Continuer|متابعة
co.who|À qui s’adresse AlgaSat ?|لمن صُمّم AlgaSat؟
co.prev|Secteur précédent|القطاع السابق
co.forward|Secteur suivant|القطاع التالي
sector.1|Fermes aquacoles|مزارع الأحياء المائية
sector.2|Dessalement|تحلية المياه
sector.3|Bureaux d’études|مكاتب الدراسات
sector.4|Exploitations conchylicoles|مزارع المحار
sector.5|Institutions et collectivités|المؤسسات والجماعات المحلية
sector.6|Investisseurs et porteurs de projets|المستثمرون وأصحاب المشاريع
sector.7|Centres de purification et d’expédition|مراكز التنقية والشحن
co.solutions|Solutions|الحلول
co.sectors|Secteurs|القطاعات
co.platform|Plateforme|المنصة
co.info|Informations|معلومات
co.site|Rapport de site|تقرير الموقع
co.farms|Aquaculture|تربية الأحياء المائية
co.studies|Études et collectivités|الدراسات والجماعات المحلية
co.past|Comprendre hier.|افهم الماضي.
co.now|Surveiller aujourd’hui.|راقب الحاضر.
co.future|Anticiper demain.|استشرف المستقبل.
co.map|Explorer la carte|استكشف الخريطة
co.zone|Zone|المنطقة
page.limit|AlgaSat ne détecte pas les toxines et ne remplace pas les analyses officielles.|لا يكشف AlgaSat السموم ولا يحل محل التحاليل الرسمية.
page.coast|Littoral marocain|الساحل المغربي
page.chl|Chlorophylle|الكلوروفيل
page.ref|Référence saisonnière|المرجع الموسمي
page.normal|la normale saisonnière|المعدل الموسمي
page.field|Vérification terrain|التحقق الميداني
page.cloud|Les nuages peuvent limiter les observations.|قد تحدّ الغيوم من الرصد.
page.zone|1 zone de {size} × {size} km max.|منطقة واحدة بحد أقصى {size} × {size} كم
page.zones|{count} zones de {size} × {size} km max.|{count} مناطق بحد أقصى {size} × {size} كم لكل منطقة
page.or|E-mail ou Telegram|البريد الإلكتروني أو تيليغرام
page.and|E-mail et Telegram|البريد الإلكتروني وتيليغرام
page.both|Bulletins en français et en arabe|نشرات بالفرنسية والعربية
page.none|Aucun destinataire supplémentaire|لا مستلمين إضافيين
page.more|{count} destinataires supplémentaires|{count} مستلمين إضافيين
page.csv|et export CSV|وتصدير CSV
page.request|Demander un accès|طلب الوصول
page.contact|Nous contacter|تواصلوا معنا
explorer.title|Votre zone de suivi|منطقة المتابعة
explorer.search|Rechercher un lieu ou des coordonnées|ابحثوا عن مكان أو إحداثيات
explorer.find|Rechercher|بحث
explorer.tools|Outils de sélection|أدوات التحديد
explorer.place|Placer|تحديد
explorer.draw|Dessiner|رسم
explorer.clear|Effacer|مسح
explorer.fullscreen|Plein écran|ملء الشاشة
explorer.layers|Fond de carte|خلفية الخريطة
explorer.satellite|Satellite|قمر اصطناعي
explorer.street|Plan|خريطة
explorer.loading|Chargement de la carte…|جارٍ تحميل الخريطة…
explorer.selected|Zone définie|تم تحديد المنطقة
explorer.help|Déplacez la carte, zoomez, puis cliquez pour placer votre zone. Faites glisser le centre ou la poignée d’angle pour l’ajuster.|حركوا الخريطة وكبروا العرض ثم انقروا لتحديد منطقتكم. اسحبوا المركز أو مقبض الزاوية لضبطها.
explorer.step|01 / Définir le périmètre|01 / تحديد النطاق
explorer.description|Repérez vos parcs et préparez votre demande de suivi.|حددوا مزارعكم واستعدوا لطلب المتابعة.
explorer.method|Méthode de sélection|طريقة التحديد
explorer.on_map|Sur la carte|على الخريطة
explorer.gps|Coordonnées GPS|إحداثيات GPS
explorer.instructions|Un clic place le centre. La poignée ajuste la taille du carré.|نقرة تحدد المركز. المقبض يضبط حجم المربع.
explorer.center|Centre de la zone|مركز المنطقة
explorer.continue|Préparer mon suivi|إعداد المتابعة
explorer.no_payment|Sans paiement · Zone à confirmer avec notre équipe|دون دفع · تؤكد المنطقة مع فريقنا
explorer.map_note|Fonds cartographiques Esri / OpenStreetMap. L’imagerie n’est pas en temps réel et ne mesure pas la chlorophylle. Le suivi pilote reste centré sur le Souss-Massa.|خرائط Esri وOpenStreetMap. الصور ليست مباشرة ولا تقيس الكلوروفيل. تتركز المتابعة التجريبية في سوس ماسة.
explorer.hero_signal|Du satellite à vos parcs|من القمر الاصطناعي إلى مزارعكم.
explorer.illustration|Illustration générée par IA · site fictif|صورة مولدة بالذكاء الاصطناعي · موقع تخيلي
explorer.bulletins|Bulletins bilingues|نشرات بلغتين
explorer.field|Vérifications sur le terrain|التحقق الميداني
explorer.signal|Comprendre avant d’agir|الفهم قبل التصرف
explorer.story_title|Un signal clair pour cibler vos vérifications.|إشارة واضحة لتحديد مواضع التحقق.
explorer.story_text|Comparez la chlorophylle à sa normale saisonnière pour préparer vos contrôles sur le terrain.|قارنوا الكلوروفيل بالمعدل الموسمي للتحضير للتحقق الميداني.
explorer.field_alt|Illustration réaliste d’un technicien prélevant de l’eau près de parcs conchylicoles.|صورة توضيحية واقعية لتقني يأخذ عينة مياه قرب مزارع الصدفيات.
image.zones|Illustration photoréaliste : parcs ostréicoles vus du ciel dans une lagune côtière.|صورة توضيحية واقعية لمزارع المحار من الجو في بحيرة ساحلية.
image.satellite|Illustration d’un satellite d’observation au-dessus du littoral.|صورة توضيحية لقمر اصطناعي يرصد الساحل.
image.disclosure|Visuels d’illustration, dont des images générées par IA ; ils ne représentent pas des observations réelles ni des mesures AlgaSat.|صور توضيحية، منها صور مولدة بالذكاء الاصطناعي؛ لا تمثل أرصاداً حقيقية أو قياسات AlgaSat.
landing.see_image|Illustration photoréaliste de rangées de poches à huîtres vues du ciel.|صورة توضيحية واقعية لصفوف أكياس تربية المحار من الجو.
landing.understand_image|Illustration photoréaliste d’une analyste consultant une carte des parcs conchylicoles.|صورة توضيحية واقعية لمحللة تراجع خريطة مزارع الصدفيات.
landing.coordinate_image|Illustration photoréaliste de deux professionnels consultant une carte sur tablette près des parcs à huîtres.|صورة توضيحية واقعية لمهنيين يراجعان خريطة على جهاز لوحي قرب مزارع المحار.
site.chl_image|Illustration photoréaliste des eaux côtières entourant des parcs à huîtres, sans mesure de chlorophylle.|صورة توضيحية واقعية للمياه الساحلية المحيطة بمزارع المحار، دون قياس للكلوروفيل.
site.baseline_image|Illustration photoréaliste d’un poste d’analyse avec archives de vues aériennes de parcs à huîtres.|صورة توضيحية واقعية لمحطة تحليل مع أرشيف صور جوية لمزارع المحار.
site.quality_image|Illustration photoréaliste de nuages masquant une partie des zones conchylicoles vues du ciel.|صورة توضيحية واقعية لغيوم تحجب جزءاً من مناطق تربية الصدفيات من الجو.
site.bulletin_image|Illustration photoréaliste d’une analyste examinant une carte et une courbe près de parcs à huîtres.|صورة توضيحية واقعية لمحللة تراجع خريطة ومنحنى قرب مزارع المحار.
site.history_image|Illustration photoréaliste de vues aériennes archivées et d’un historique sur ordinateur.|صورة توضيحية واقعية لصور جوية مؤرشفة وسجل على حاسوب.
site.export_image|Illustration photoréaliste d’un ordinateur affichant une carte conchylicole et un tableau de données.|صورة توضيحية واقعية لحاسوب يعرض خريطة لمزارع الصدفيات وجدول بيانات.
site.growers_image|Parcs à huîtres à marée basse.|مزارع المحار أثناء الجزر.
site.centres_image|Illustration photoréaliste d’une équipe de centre d’expédition, avec huîtres, moules et carte sur tablette.|صورة توضيحية واقعية لفريق مركز شحن مع المحار وبلح البحر وخريطة على جهاز لوحي.
site.organisations_image|Illustration photoréaliste d’une analyste suivant les zones conchylicoles sur un écran cartographique.|صورة توضيحية واقعية لمحللة تتابع مناطق تربية الصدفيات على شاشة خرائط.
saas.pilot|Programme pilote|البرنامج التجريبي
saas.join|Demander un accès pilote|طلب وصول تجريبي
saas.headline|Sachez quand vérifier vos parcs.|اعرفوا متى تتحققون من مزارعكم.
saas.intro|Suivez la chlorophylle par satellite et repérez les zones à vérifier sur le littoral du Souss-Massa.|تابعوا الكلوروفيل عبر الأقمار الاصطناعية وحددوا المناطق التي تستدعي التحقق على ساحل سوس ماسة.
saas.try|Essayer la carte|تجربة الخريطة
saas.sample|Données d’exemple|بيانات توضيحية
saas.sample_zone|Zone de démonstration · Souss-Massa|منطقة توضيحية · سوس ماسة
saas.example|Exemple fictif|مثال افتراضي
saas.lab|AlgaSat aide à orienter les vérifications. Il ne détecte pas les toxines et ne remplace pas les analyses officielles.|يساعد AlgaSat في توجيه الفحوص. لا يكشف السموم ولا يحل محل التحاليل الرسمية.
saas.map_title|Votre zone, en quelques secondes.|منطقتكم في ثوانٍ.
saas.map_intro|Recherchez un lieu, puis ajustez le carré de suivi sur la carte.|ابحثوا عن مكان، ثم اضبطوا مربع المتابعة على الخريطة.
saas.selected|Zone sélectionnée|المنطقة المحددة
saas.one_zone|1 zone suivie|منطقة متابعة واحدة
saas.area|Surface du carré|مساحة المربع
saas.map_note|Cette démo prépare une zone ; elle ne recherche pas d’observations en direct.|تحدد هذه التجربة منطقة ولا تبحث عن أرصاد مباشرة.
saas.show_bulletin|Voir un exemple de bulletin|عرض نشرة توضيحية
saas.map_limits|La démo est limitée à l’emprise de cette image du Souss-Massa.|التجربة محدودة بنطاق هذه الصورة لسوس ماسة.
saas.map_invalid|Le carré doit rester dans la zone visible. Ajustez ses coordonnées ou sa taille.|يجب أن يبقى المربع داخل النطاق المرئي. اضبطوا إحداثياته أو حجمه.
saas.workflow|Du satellite à la vérification|من القمر الاصطناعي إلى الفحص
saas.step1|Définissez votre zone|حددوا منطقتكم
saas.step1_text|Placez votre parc sur la carte et ajustez le carré de suivi.|حددوا مزرعتكم على الخريطة واضبطوا مربع المتابعة.
saas.step2|Interprétez le signal|فسّروا الإشارة
saas.step2_text|Comparez la chlorophylle à la normale saisonnière.|قارنوا الكلوروفيل بالمعدل الموسمي.
saas.step3|Organisez la vérification|نظموا الفحص
saas.step3_text|Partagez le bulletin et préparez le contrôle sur le terrain.|شاركوا النشرة مع فريقكم واستعدوا للمراقبة الميدانية.
saas.product_title|Vos outils de suivi|أدوات المتابعة
saas.product_intro|Aperçu de l’application avec des données fictives.|نظرة على التطبيق ببيانات افتراضية.
saas.feature1|Vos parcs, sur un seul tableau de bord.|مزارعكم في لوحة متابعة واحدة.
saas.feature1_text|Repérez les zones à vérifier et ouvrez la dernière observation depuis la carte ou la liste.|حددوا المناطق التي تحتاج إلى تحقق وافتحوا آخر رصد من الخريطة أو القائمة.
saas.feature2|Une courbe, avec sa référence saisonnière.|منحنى مع مرجعه الموسمي.
saas.feature2_text|Avec Pro et Institution, consultez 60 jours d’historique. Les lacunes restent visibles quand une observation manque.|مع Pro وInstitution، راجعوا سجل 60 يوماً. تبقى الفجوات ظاهرة عند غياب رصد.
saas.feature3|Des alertes adaptées à votre équipe.|تنبيهات تناسب فريقكم.
saas.feature3_text|Choisissez la langue des bulletins et les canaux de réception selon votre offre.|اختاروا لغة النشرات وقنوات الاستلام حسب عرضكم.
saas.fullscreen|Agrandir la capture|تكبير اللقطة
saas.screenshot1|Exemple de tableau de bord avec trois zones fictives et leur carte.|لوحة متابعة بثلاث مناطق افتراضية وخريطتها.
saas.screenshot2|Exemple de courbe de chlorophylle et de plage saisonnière sur 60 jours.|مثال لمنحنى الكلوروفيل والنطاق الموسمي على مدى 60 يوماً.
saas.screenshot3|Aperçu des réglages de langue et des canaux d’alerte.|معاينة لإعدادات اللغة وقنوات التنبيه.
saas.proof_title|Sur le littoral du Souss-Massa.|على ساحل سوس ماسة.
saas.proof_text|Avec les conchyliculteurs de la région, nous évaluons l’utilité du suivi satellite pour préparer les contrôles sur le terrain.|نقيّم مع مربّي الصدفيات في المنطقة فائدة المتابعة بالأقمار الاصطناعية للتحضير للتحقق الميداني.
saas.source|Source prévue|المصدر المرتقب
saas.source_text|Copernicus Marine est la source prévue pour le suivi de la chlorophylle. Les cartes de contexte ne sont pas des cartes de concentration.|كوبرنيكوس البحرية هي المصدر المقرر لمتابعة الكلوروفيل. خرائط الخلفية ليست خرائط تركيز.
saas.frequency|Disponibilité|التوفر
saas.frequency_text|La fréquence et la résolution du flux retenu seront confirmées pour le pilote. Pas de suivi en temps réel garanti ; nuages et couverture peuvent limiter les observations.|سيتم تأكيد وتيرة التدفق المختار ودقته في البرنامج التجريبي. لا تُضمن متابعة آنية، وقد تحد الغيوم والتغطية من الأرصاد.
saas.status|Ce qui est prêt à essayer|ما هو جاهز للتجربة
saas.status_text|La carte, les zones, les bulletins et l’historique sont consultables dans l’application. L’alimentation des observations et l’activation des alertes restent à valider pendant le pilote.|يمكن تجربة الخريطة والمناطق والنشرات والسجل في التطبيق. تغذية الأرصاد وتفعيل التنبيهات ما زالا بحاجة إلى تحقق خلال البرنامج التجريبي.
saas.pricing|Une offre selon votre nombre de zones.|عرض حسب عدد مناطقكم.
saas.pricing_note|Tarifs indicatifs du programme pilote, à confirmer avant tout engagement.|عروض استرشادية للبرنامج التجريبي. تُؤكد الشروط قبل أي التزام.
saas.institution|Parlons de vos besoins|لنتحدث عن احتياجاتكم
saas.faq_frequency|À quelle fréquence les données sont-elles mises à jour ?|ما وتيرة تحديث البيانات؟
saas.faq_pilot|Comment rejoindre le programme pilote ?|كيف أنضم إلى البرنامج التجريبي؟
saas.faq_pilot_answer|Envoyez une demande avec votre organisation et les zones que vous souhaitez suivre. Les conditions du pilote seront à confirmer ensemble.|أرسلوا طلباً بمؤسستكم والمناطق المراد متابعتها. تُحدد شروط البرنامج التجريبي معاً.
saas.final_title|Préparez la prochaine vérification de vos parcs.|استعدوا للفحص القادم لمزارعكم.
saas.final_text|Parlons de vos zones et de vos attentes pour le suivi satellite.|لنتحدث عن مناطقكم وتوقعاتكم من المتابعة الفضائية.
saas.terms|Conditions du pilote|شروط البرنامج التجريبي
saas.privacy|Confidentialité|الخصوصية
saas.contact|Contact|التواصل
saas.contact_intro|Décrivez vos zones et vos besoins. Votre demande sera enregistrée pour notre équipe.|صفوا مناطقكم واحتياجاتكم. سيُحفظ طلبكم لفريقنا.
saas.name|Votre nom|اسمكم
saas.email|E-mail|البريد الإلكتروني
saas.org|Organisation|المؤسسة
saas.message|Vos zones et vos besoins|مناطقكم واحتياجاتكم
saas.submit|Envoyer la demande|إرسال الطلب
saas.sent|Votre demande est enregistrée. Aucun paiement n’a été effectué.|تم حفظ طلبكم. لم يُجر أي دفع.
saas.request_note|Ces informations servent à traiter votre demande. Consultez la notice de confidentialité.|تُستخدم هذه المعلومات لمعالجة طلبكم. اطلعوا على إشعار الخصوصية.
saas.operator_pending|Les coordonnées publiques de l’exploitant sont en cours de publication. Ce site est une version pilote.|بيانات التواصل العامة للمشغل قيد النشر. هذا الموقع نسخة تجريبية.
saas.terms_intro|Informations sur le fonctionnement actuel du pilote ; les conditions contractuelles définitives restent à confirmer avant un engagement.|معلومات عن العمل الحالي للبرنامج التجريبي؛ تُؤكد الشروط التعاقدية النهائية قبل الالتزام.
saas.terms_access|L’accès est destiné à évaluer le suivi des zones conchylicoles. Les données de démonstration sont fictives. Les tarifs affichés sont indicatifs ; le paiement de cette version est simulé.|الوصول مخصص لتقييم متابعة مناطق تربية الصدفيات. بيانات العرض افتراضية والأسعار استرشادية؛ الدفع في هذه النسخة محاكى.
saas.privacy_data|Le site conserve les informations de compte, les zones, les préférences d’alerte et les destinataires renseignés. Le formulaire de contact conserve votre nom, e-mail, organisation, message et date d’envoi.|يحفظ الموقع معلومات الحساب والمناطق وإعدادات التنبيه والمستلمين. يحفظ نموذج التواصل الاسم والبريد والمؤسسة والرسالة وتاريخ الإرسال.
saas.privacy_use|Ces informations servent à gérer l’accès, le suivi demandé et les demandes de pilote. Les demandes de contact sont accessibles aux administrateurs autorisés de l’application.|تُستخدم المعلومات لإدارة الوصول والمتابعة والطلبات التجريبية. طلبات التواصل متاحة لمسؤولي التطبيق المخولين.
saas.privacy_cookies|Des cookies de session et de protection des formulaires sont utilisés. Les préférences de langue sont liées à la session. Aucun outil publicitaire n’est intégré à cette version.|تُستخدم ملفات جلسة وحماية النماذج، وترتبط اللغة بالجلسة. لا تتضمن هذه النسخة أدوات إعلانية.
saas.privacy_requests|Pour demander une correction ou une suppression, utilisez le formulaire de contact en précisant le compte concerné. Les coordonnées de l’exploitant et la politique de conservation doivent être finalisées avant l’ouverture publique.|لطلب تصحيح أو حذف، استخدموا نموذج التواصل مع تحديد الحساب. يجب استكمال بيانات المشغل وسياسة الاحتفاظ قبل الإطلاق العام.
site.home|Accueil|الرئيسية
site.solutions|Usages|الاستخدامات
site.portal|Accéder au portail|الدخول إلى المنصة
site.explore|Explorer ma zone|استكشاف منطقتي
site.preview|Préparer votre suivi|إعداد المتابعة
site.preview_intro|Deux étapes : votre zone, puis votre offre.|خطوتان: منطقتكم، ثم عرضكم.
site.area|Votre zone d’intérêt|منطقة اهتمامكم
site.map_help|Placez un point sur la carte ou renseignez vos coordonnées.|حددوا نقطة على الخريطة أو أدخلوا إحداثياتكم.
site.offer|Votre offre de suivi|عرض المتابعة
site.preview_cta|Visualiser ma zone|معاينة منطقتي
site.preview_empty|Votre suivi commence ici|متابعتكم تبدأ هنا
site.preview_note|Explorez la carte et ajustez votre zone. Créez ensuite un compte pour activer le suivi.|استكشفوا الخريطة واضبطوا منطقتكم. ثم أنشئوا حساباً لتفعيل المتابعة.
site.preview_ready|Votre zone en un coup d’œil|منطقتكم في لمحة
site.preview_unsaved|Aperçu uniquement. La zone sera à définir dans votre compte après le choix de l’offre.|هذه معاينة فقط. ستحددون المنطقة في حسابكم بعد اختيار العرض.
site.preview_invalid|Choisissez un point dans le secteur couvert.|اختاروا نقطة داخل النطاق المغطى.
site.coverage|Littoral marocain|الساحل المغربي
site.coverage_sub|Secteur pilote Souss-Massa|المنطقة التجريبية سوس ماسة
site.observations|Observations satellite|الرصد الفضائي
site.observations_sub|Données Copernicus Marine|بيانات كوبرنيكوس البحرية
site.alerts|Alertes partagées|تنبيهات مشتركة
site.alerts_sub|E-mail et Telegram selon l’offre|البريد وتيليغرام حسب العرض
site.bilingual|Français & arabe|الفرنسية والعربية
site.bilingual_sub|Des bulletins pour votre équipe|نشرات لفريقكم
site.editorial_tag|Surveillance des eaux côtières|مراقبة المياه الساحلية
site.editorial_title|Vos zones côtières, réunies dans un seul espace.|مناطقكم الساحلية في مكان واحد.
site.editorial_lead|Repérez vos parcs, suivez les observations disponibles et retrouvez les informations utiles à votre surveillance.|حددوا مزارعكم، وتابعوا الأرصاد المتاحة، واطلعوا على المعلومات المفيدة للمراقبة.
site.satellite_tag|De l’observation à la décision|من الرصد إلى القرار
site.satellite_title|Un regard depuis l’espace. Des repères pour agir sur le terrain.|نظرة من الفضاء. مؤشرات للعمل الميداني.
site.satellite_lead|AlgaSat compare la chlorophylle à sa référence saisonnière pour vous aider à organiser la surveillance et les prélèvements.|يقارن AlgaSat الكلوروفيل بمرجعه الموسمي لمساعدتكم على تنظيم المراقبة وأخذ العينات.
site.services_title|Localiser, comprendre et partager|تحديد المواقع والفهم والمشاركة
site.data_title|Les informations qui accompagnent votre suivi|المعلومات التي تدعم متابعتكم
site.data_intro|Une lecture claire de vos zones, de l’observation au bulletin.|قراءة واضحة لمناطقكم، من الرصد إلى النشرة.
site.chl|Chlorophylle|الكلوروفيل
site.chl_tag|Observations disponibles|الأرصاد المتاحة
site.chl_desc|Suivez le niveau de chlorophylle dans les eaux autour de vos parcs.|تابعوا مستوى الكلوروفيل في المياه المحيطة بمزارعكم.
site.baseline|Référence saisonnière|المرجع الموسمي
site.baseline_tag|Une comparaison dans le temps|مقارنة عبر الزمن
site.baseline_desc|Situez chaque observation par rapport à la plage habituelle de la saison.|قارنوا كل رصد بالنطاق المعتاد للموسم.
site.quality|Qualité des données|جودة البيانات
site.quality_tag|Date et couverture|التاريخ والتغطية
site.quality_desc|Vérifiez la date de l’image et sa couverture exploitable avant d’interpréter le résultat.|تحققوا من تاريخ الصورة وتغطيتها الصالحة قبل تفسير النتيجة.
site.bulletin|Bulletins de suivi|نشرات المتابعة
site.bulletin_tag|En français et en arabe|بالفرنسية والعربية
site.bulletin_desc|Un statut et des indications pour coordonner votre surveillance.|حالة ومؤشرات لتنسيق المراقبة.
site.history|Historique des observations|سجل الأرصاد
site.history_tag|60 jours · Pro et Institution|60 يوماً · Pro وInstitution
site.history_desc|Retrouvez les évolutions récentes et comparez-les à la référence saisonnière.|اطلعوا على التطورات الأخيرة وقارنوها بالمرجع الموسمي.
site.export|Export des données|تصدير البيانات
site.export_tag|CSV · Institution|CSV · Institution
site.export_desc|Retrouvez vos observations dans un fichier pour vos analyses et comptes rendus.|احصلوا على أرصادكم في ملف لتحليلاتكم وتقاريركم.
site.learn|En savoir plus|معرفة المزيد
site.audience_tag|À chaque métier, son suivi|متابعة لكل مهنة
site.audience_title|Une même information. Plusieurs façons d’agir.|معلومة واحدة. طرق متعددة للعمل.
site.growers|Exploitations conchylicoles|مزارع الصدفيات
site.centres|Centres d’expédition|مراكز الشحن
site.organisations|Organismes de surveillance|هيئات المراقبة
site.growers_title|Gardez vos parcs et votre équipe dans le même champ de vision.|تابعوا مزارعكم وفريقكم في رؤية واحدة.
site.growers_desc|Localisez vos zones, consultez les bulletins disponibles et organisez les vérifications sur le terrain.|حددوا مناطقكم، واطلعوا على النشرات المتاحة، ونظموا الفحوص الميدانية.
site.centres_title|Coordonnez le suivi de plusieurs zones côtières.|نسقوا متابعة مناطق ساحلية متعددة.
site.centres_desc|Réunissez vos zones et les destinataires de vos alertes pour partager les informations utiles.|اجمعوا مناطقكم ومستلمي التنبيهات لمشاركة المعلومات المفيدة.
site.organisations_title|Une vue d’ensemble pour vos campagnes de surveillance.|رؤية شاملة لحملات المراقبة.
site.organisations_desc|Suivez plusieurs zones, consultez leur historique et exportez les observations avec l’offre Institution.|تابعوا مناطق متعددة، وراجعوا سجلها، وصدّروا الأرصاد مع عرض Institution.
site.pricing_tag|Des offres adaptées à vos zones|عروض تناسب مناطقكم
site.pricing_title|Votre suivi, à la bonne échelle.|متابعتكم بالحجم المناسب.
site.popular|Pour les équipes|للفرق
site.steps_tag|Bien démarrer|البداية
site.steps_title|Du premier repère au premier bulletin|من أول علامة إلى أول نشرة
site.step1|Créez votre compte|أنشئوا حسابكم
site.step1_desc|Renseignez votre organisation et choisissez votre langue.|أدخلوا مؤسستكم واختاروا لغتكم.
site.step2|Choisissez une offre|اختاروا عرضاً
site.step2_desc|Ajustez le nombre de zones et les options aux besoins de votre équipe.|اختاروا عدد المناطق والخيارات حسب احتياجات فريقكم.
site.step3|Placez votre zone|حددوا منطقتكم
site.step3_desc|Cliquez sur la carte ou saisissez vos coordonnées, puis ajustez la taille.|انقروا على الخريطة أو أدخلوا إحداثياتكم، ثم اضبطوا الحجم.
site.step4|Configurez les alertes|اضبطوا التنبيهات
site.step4_desc|Choisissez vos canaux et ajoutez les destinataires prévus par votre offre.|اختاروا القنوات وأضيفوا المستلمين حسب عرضكم.
site.step5|Consultez le suivi|اطلعوا على المتابعة
site.step5_desc|Retrouvez le bulletin dès qu’une observation et sa référence sont exploitables.|اطلعوا على النشرة عند توفر رصد ومرجع صالحين.
site.why_tag|Pourquoi AlgaSat|لماذا AlgaSat
site.why_title|Un suivi lisible, pensé pour le terrain.|متابعة واضحة مصممة للعمل الميداني.
site.why1|Vos zones, vos repères|مناطقكم ومعالمكم
site.why1_desc|Une carte centrée sur les zones que vous avez choisies.|خريطة تركز على المناطق التي اخترتموها.
site.why2|Un contexte saisonnier|سياق موسمي
site.why2_desc|Une observation se comprend mieux avec sa référence habituelle.|يسهل فهم الرصد بمقارنته بمرجعه المعتاد.
site.why3|Une qualité visible|جودة واضحة
site.why3_desc|La date et la couverture restent accessibles avec chaque observation.|يبقى تاريخ كل رصد وتغطيته متاحين.
site.why4|Une équipe informée|فريق مطلع
site.why4_desc|Des alertes par e-mail ou Telegram selon votre offre.|تنبيهات بالبريد الإلكتروني أو تيليغرام حسب عرضكم.
site.why5|Deux langues, un bulletin|لغتان ونشرة واحدة
site.why5_desc|Le suivi est disponible en français et en arabe.|المتابعة متاحة بالفرنسية والعربية.
site.why6|Les analyses restent la référence|التحاليل تبقى المرجع
site.why6_desc|AlgaSat aide à orienter les vérifications ; il ne remplace pas les analyses officielles.|يساعد AlgaSat في توجيه الفحوص ولا يحل محل التحاليل الرسمية.
site.start_tag|Préparez votre prochaine observation|استعدوا للرصد القادم
site.start_title|Prêt à suivre vos eaux de plus près ?|مستعدون لمتابعة مياهكم عن قرب؟
site.start_desc|Créez votre espace, choisissez votre offre et définissez vos premières zones de suivi.|أنشئوا مساحتكم، واختاروا عرضكم، وحددوا مناطق المتابعة الأولى.
site.faq_intro|Quelques réponses avant de commencer votre suivi.|إجابات قبل بدء المتابعة.
site.footer_product|La plateforme|المنصة
site.footer_resources|Ressources|الموارد
landing.eyebrow|Le suivi satellite des exploitations conchylicoles|الرصد الفضائي لمزارع الصدفيات
landing.headline|Vos parcs en mer.|مزارعكم في البحر.
landing.headline_accent|Une vue d’ensemble.|رؤية شاملة.
landing.intro|Observez les eaux autour de vos parcs, suivez la chlorophylle et partagez les bulletins avec votre équipe.|راقبوا المياه المحيطة بمزارعكم، وتابعوا الكلوروفيل، وشاركوا النشرات مع فريقكم.
landing.benefit1|Vos zones, réunies sur une carte|مناطقكم مجتمعة على خريطة
landing.benefit2|La chlorophylle comparée à sa référence saisonnière|مقارنة الكلوروفيل بمرجعه الموسمي
landing.benefit3|Des bulletins en français et en arabe|نشرات بالفرنسية والعربية
landing.for|Pensé pour les métiers de la conchyliculture|مصمم للعاملين في تربية الصدفيات
landing.overview|Observer. Comprendre. Agir.|المراقبة. الفهم. العمل.
landing.features|Du large à votre écran.|من البحر إلى شاشتكم.
landing.see|Situez vos parcs.|حددوا مواقع مزارعكم.
landing.see_detail|Définissez vos zones de suivi sur le littoral du Souss-Massa.|حددوا مناطق المتابعة على ساحل سوس ماسة.
landing.understand|Lisez les évolutions.|افهموا التغيرات.
landing.understand_detail|Retrouvez le statut, la date et la qualité de chaque observation.|اطلعوا على حالة كل رصد وتاريخه وجودته.
landing.coordinate|Informez votre équipe.|أبلغوا فريقكم.
landing.coordinate_detail|Un bulletin et des alertes sur les canaux que vous utilisez.|نشرة وتنبيهات عبر القنوات التي تستخدمونها.
landing.location|Localiser|تحديد الموقع
landing.coastal|Un regard sur les eaux côtières|نظرة على المياه الساحلية
landing.zone_title|Votre exploitation. Votre zone de suivi.|مزرعتكم. منطقة متابعتكم.
landing.zone_check1|Repère sur la carte ou coordonnées GPS|علامة على الخريطة أو إحداثيات GPS
landing.zone_check2|Taille ajustable selon votre offre|مساحة قابلة للتعديل حسب عرضكم
landing.observation|Comprendre|الفهم
landing.history_title|Une observation prend du sens dans le temps.|الرصد يكتسب معناه مع مرور الوقت.
landing.quality|Date et qualité des observations|تاريخ الرصد وجودته
landing.transmission|Partager|المشاركة
landing.team|Votre équipe, informée|فريقكم على اطلاع
landing.alert_title|Le bon bulletin, au bon endroit.|النشرة المناسبة في المكان المناسب.
landing.alert_check1|E-mail, Telegram ou les deux selon votre offre|البريد الإلكتروني أو تيليغرام أو كلاهما حسب عرضكم
landing.alert_check2|Destinataires et langue configurables|إعداد المستلمين واللغة
landing.cta|Gardez un œil sur vos eaux.|ابقوا على اطلاع بحالة مياهكم.
landing.faq_label|En pratique|عملياً
landing.faq|Quelques repères avant de commencer.|ما تحتاجون معرفته قبل البدء.
landing.faq1|Que suit AlgaSat ?|ما الذي يتابعه AlgaSat؟
landing.answer1|AlgaSat compare la chlorophylle observée par satellite à sa normale saisonnière pour vous aider à cibler les vérifications sur le terrain.|يتابع AlgaSat الكلوروفيل في مناطقكم الساحلية ويقارنه بمرجع موسمي لمساعدتكم على تنظيم المراقبة.
landing.faq2|Les images sont-elles toujours disponibles ?|هل الصور متاحة دائماً؟
landing.answer2|La disponibilité dépend des observations et de leur qualité. La date et la couverture utile sont affichées. Une absence de données est signalée.|يعتمد توفر الصور على الرصد وجودته. يظهر التاريخ ونسبة التغطية المفيدة، ويُشار إلى غياب البيانات.
landing.faq3|Comment commencer ?|كيف أبدأ؟
landing.answer3|Créez un compte, choisissez une offre, puis placez votre première zone et configurez vos alertes.|أنشئوا حساباً واختاروا عرضاً، ثم حددوا منطقتكم الأولى واضبطوا التنبيهات.
landing.faq4|Le bulletin remplace-t-il les analyses officielles ?|هل تحل النشرة محل التحاليل الرسمية؟
landing.answer4|Le bulletin aide à orienter la surveillance et les prélèvements. La mesure des toxines et les décisions sanitaires relèvent des analyses et des autorités compétentes.|تساعد النشرة في توجيه المراقبة وأخذ العينات. ويعود قياس السموم والقرارات الصحية إلى التحاليل والجهات المختصة.
landing.history_clean|Le suivi, au fil des saisons.|المتابعة عبر الفصول.
landing.questions|Questions fréquentes|الأسئلة الشائعة
nav.skip|Aller au contenu|انتقل إلى المحتوى
nav.main|Navigation principale|القائمة الرئيسية
nav.pricing|Tarifs|الأسعار
nav.signup|Créer un compte|إنشاء حساب
nav.login|Connexion|تسجيل الدخول
nav.logout|Se déconnecter|تسجيل الخروج
nav.account|Mon compte|حسابي
nav.dashboard|Mes zones|مناطقي
nav.language|العربية|Français
nav.contact|Contact|التواصل
nav.legal|Mentions légales|المعلومات القانونية
action.save|Enregistrer|حفظ
action.back|Retour|رجوع
action.continue|Continuer|متابعة
action.retry|Réessayer|إعادة المحاولة
action.cancel|Annuler|إلغاء
action.copy|Copier|نسخ
action.copied|Copié|تم النسخ
action.remove|Retirer|إزالة
action.busy|Traitement en cours…|جارٍ التنفيذ…
action.show|Afficher|إظهار
action.hide|Masquer|إخفاء
home.title|Vos zones conchylicoles, vues par satellite.|مناطق تربية الصدفيات كما ترصدها الأقمار الاصطناعية.
home.subject|Vos zones conchylicoles,|مناطق تربية الصدفيات
home.method|vues par satellite.|كما ترصدها الأقمار الاصطناعية.
home.intro|Suivez la chlorophylle autour de vos parcs. Recevez vos bulletins et alertes par e-mail ou Telegram, en français ou en arabe.|تابعوا الكلوروفيل قرب مناطق التربية وتلقّوا النشرات والتنبيهات بالبريد الإلكتروني أو تيليغرام، بالفرنسية أو العربية.
home.explore|Découvrir le suivi|استكشفوا المتابعة
home.coast|Littoral du Souss-Massa|ساحل سوس ماسة
home.map_alt|Image satellite du littoral du Souss-Massa et de la baie d’Agadir.|صورة فضائية لساحل سوس ماسة وخليج أكادير.
home.map_labels|Repères|المعالم
home.agadir|Agadir|أكادير
home.ocean|Océan Atlantique|المحيط الأطلسي
home.features|Carte, bulletin et alertes|الخريطة والنشرة والتنبيهات
home.features_short|Fonctions|الميزات
home.zones|Tracez votre zone|حددوا منطقتكم
home.zones_detail|Placez un repère ou saisissez les coordonnées GPS, puis ajustez la taille du carré.|ضعوا علامة أو أدخلوا إحداثيات GPS، ثم اضبطوا حجم المربع.
home.history|60 jours de suivi|متابعة على مدى 60 يوماً
home.history_detail|Avec Pro ou Institution, comparez la chlorophylle à sa plage habituelle pour la saison.|قارنوا الكلوروفيل بنطاقه المعتاد للموسم مع عرض Pro أو Institution.
home.schematic|Schéma sans mesures|رسم توضيحي بلا قياسات
home.chart_all|Vue d’ensemble|نظرة عامة
home.chart_curve|Chlorophylle|الكلوروفيل
home.chart_band|Plage saisonnière|النطاق الموسمي
home.alerts|Les alertes de votre équipe|تنبيهات فريقكم
home.alerts_detail|Choisissez vos canaux d’alerte et ajoutez des destinataires selon votre offre.|اختاروا قنوات التنبيه وأضيفوا مستلمين حسب عرضكم.
home.process|Du satellite au bulletin|من الرصد إلى النشرة
home.process1|Copernicus Marine observe les eaux côtières.|يرصد Copernicus Marine المياه الساحلية.
home.process2|AlgaSat compare la chlorophylle à la référence saisonnière.|يقارن AlgaSat مستوى الكلوروفيل بالمرجع الموسمي.
home.process3|Le bulletin indique la suite à donner.|توضح النشرة الإجراء التالي.
home.workflows|Suivre une zone, réagir à une alerte|متابعة منطقة والاستجابة لتنبيه
home.workflows_short|Suivi et alertes|المتابعة والتنبيهات
home.routine|Au quotidien|المتابعة اليومية
home.routine1|Ouvrez la carte et choisissez votre zone.|افتحوا الخريطة واختاروا منطقتكم.
home.routine2|Vérifiez le statut, la date et la qualité de l’image.|تحقّقوا من الحالة وتاريخ الصورة وجودتها.
home.routine3|Consultez le bulletin et l’historique disponible.|اطلعوا على النشرة والسجل المتاح.
home.after|Après une alerte|بعد وصول تنبيه
home.after1|Ouvrez le bulletin depuis l’alerte.|افتحوا النشرة من التنبيه.
home.after2|Lisez le conseil et vérifiez la couverture de l’image.|اطلعوا على النصيحة ونسبة تغطية الصورة.
home.after3|Coordonnez la surveillance ou les prélèvements avec votre équipe.|نسّقوا المراقبة أو أخذ العينات مع فريقكم.
home.statuses|Comprendre les statuts|فهم الحالات
home.statuses_short|Statuts|الحالات
home.audience|Pour les exploitations conchylicoles, les centres d’expédition et les organismes de surveillance.|لمزارع الصدفيات ومراكز الشحن وهيئات المراقبة.
home.lab|Les analyses officielles déterminent la suite à donner. La mesure des toxines relève du laboratoire.|تحدد التحاليل الرسمية الخطوة التالية. وقياس السموم من اختصاص المختبر.
home.photo_work|Travail sur les parcs à huîtres à marée basse.|العمل في مزارع المحار أثناء الجزر.
home.photo_beds|Rangées de parcs à huîtres sur l’estran.|صفوف من مزارع المحار على الشاطئ أثناء الجزر.
home.plan_cta|Comparer les offres|مقارنة العروض
price.title|Choisissez votre offre|اختاروا عرضكم
price.intro|Un rapport ponctuel ou un suivi par abonnement.|تقرير عند الطلب أو متابعة باشتراك.
price.once|Connaître une zone · Paiement unique|التعرّف على منطقة · دفعة واحدة
price.quote|Sur devis|حسب الطلب
price.request|Demander un devis|طلب عرض سعر
price.compare|Abonnements de surveillance|اشتراكات المراقبة
price.subtitle|Surveiller une zone et recevoir des alertes en cas de changement.|راقب منطقة وتلقّ تنبيهات عند حدوث تغيّر.
price.alerts|Alertes e-mail ou Telegram|تنبيهات بالبريد الإلكتروني أو تيليغرام
price.q1|Que contient le rapport de site ?|ماذا يتضمن تقرير الموقع؟
price.a1|Le rapport PDF présente l’historique de votre zone et l’évolution des eaux au fil des saisons et des années. Il ne remplace pas les analyses officielles.|يعرض تقرير PDF تاريخ منطقتك وتغيّر المياه عبر الفصول والسنوات. ولا يحل محل التحاليل الرسمية.
price.q2|Puis-je commander un rapport sans abonnement ?|هل يمكنني طلب تقرير دون اشتراك؟
price.a2|Oui. Indiquez la zone et la période qui vous intéressent dans votre demande de devis. Le rapport fait l’objet d’un paiement unique.|نعم. حدّد المنطقة والفترة في طلب عرض السعر. يُدفع ثمن التقرير مرة واحدة.
price.q3|Comment choisir la taille de ma zone ?|كيف أختار حجم منطقتي؟
price.a3|Choisissez un carré qui couvre votre site. La longueur maximale de chaque côté dépend de votre formule.|اختر مربعًا يغطي موقعك. يتوقف الحد الأقصى لطول الضلع على باقتك.
price.q4|Comment vais-je recevoir mes alertes ?|كيف أتلقى التنبيهات؟
price.a4|Dans les paramètres de votre compte, choisissez l’e-mail ou Telegram. Les offres Pro et Institution permettent d’activer les deux canaux.|اختر البريد الإلكتروني أو تيليغرام في إعدادات حسابك. تتيح باقتا Pro وInstitution تفعيل القناتين معًا.
price.q5|Puis-je ajouter des zones à mon abonnement ?|هل يمكنني إضافة مناطق إلى اشتراكي؟
price.a5|Oui, depuis « Mes zones », dans la limite de votre formule. Si vous avez besoin de plus de zones, contactez-nous pour adapter votre abonnement.|نعم، من صفحة «مناطقي» في حدود باقتك. تواصل معنا إذا احتجت إلى مناطق إضافية.
price.q6|Puis-je changer de formule ou résilier ?|هل يمكنني تغيير الباقة أو إلغاء الاشتراك؟
price.a6|Vous pouvez résilier depuis votre compte. Pour changer de formule, contactez notre équipe en précisant le nombre et la taille de vos zones.|يمكنك إلغاء الاشتراك من حسابك. لتغيير الباقة، تواصل مع فريقنا وحدّد عدد مناطقك وأحجامها.
price.recommended|Recommandé|موصى به
price.features|Fonctionnalités|المزايا
price.dimensions|Dimensions max. par zone|الأبعاد القصوى لكل منطقة
price.notifications|Notifications|الإشعارات
price.archive|Historique|السجل
price.days|60 jours|60 يوماً
price.included|Inclus|مشمول
price.tracking|Suivi par satellite|متابعة بالأقمار الصناعية
price.custom|Zones personnalisables|مناطق قابلة للتخصيص
price.expand|Besoin de suivre davantage de zones ?|هل تحتاجون إلى متابعة مناطق أكثر؟
price.swipe|Faites défiler pour comparer les offres.|مرّر أفقيًا لمقارنة الباقات.
price.currency|MAD|درهم
price.period|mois|شهر
price.month|MAD / mois|درهم / شهر
price.indicative|Offres indicatives du programme pilote.|عروض استرشادية للبرنامج التجريبي.
price.unset|Tarif à confirmer|السعر قيد التحديد
price.zones|Zones suivies|المناطق المتابَعة
price.size|Taille maximale par zone|الحجم الأقصى لكل منطقة
price.channels|Canaux d’alerte|قنوات التنبيه
price.single|E-mail ou Telegram|البريد الإلكتروني أو تيليغرام
price.both|E-mail et Telegram|البريد الإلكتروني وتيليغرام
price.recipients|Destinataires supplémentaires|المستلمون الإضافيون
price.history|Historique sur 60 jours|سجل 60 يوماً
price.bulletin|Bulletin en français et en arabe|نشرة بالفرنسية والعربية
price.export|Export CSV|تصدير CSV
price.pick|Choisir {plan}|اختيار {plan}
price.current|Offre actuelle|عرضكم الحالي
auth.name|Nom complet|الاسم الكامل
auth.organisation|Organisation|المؤسسة
auth.email|Adresse e-mail|البريد الإلكتروني
auth.password|Mot de passe|كلمة المرور
auth.register|Inscription|التسجيل
auth.welcome|Bon retour !|أهلاً بعودتكم!
auth.login_intro|Connectez-vous à votre espace AlgaSat.|سجّلوا الدخول إلى حسابكم في AlgaSat.
auth.existing|Déjà un compte ?|لديكم حساب؟
auth.new|Pas encore de compte ?|ليس لديكم حساب بعد؟
auth.signin|Se connecter|تسجيل الدخول
auth.create|Créer mon compte|إنشاء حسابي
auth.zones|Vos zones de suivi,|مناطق المتابعة
auth.nearby|à portée de main.|في متناول أيديكم.
auth.show|Afficher le mot de passe|إظهار كلمة المرور
auth.hide|Masquer le mot de passe|إخفاء كلمة المرور
auth.invalid|Vérifiez votre adresse e-mail et votre mot de passe.|تحقّقوا من البريد الإلكتروني وكلمة المرور.
auth.duplicate|Cette adresse est déjà utilisée.|هذا البريد الإلكتروني مستخدم بالفعل.
billing.title|Récapitulatif de l’abonnement|ملخص الاشتراك
billing.subtitle|Choisissez votre formule de surveillance.|اختر خطة المراقبة المناسبة لك.
billing.your_offer|Votre offre|خطتك
billing.monthly|Facturation mensuelle|فوترة شهرية
billing.change_plan|Changer d’offre|تغيير الخطة
billing.help_title|Besoin d’aide ?|هل تحتاج للمساعدة؟
billing.help_text|Notre équipe est là pour vous accompagner.|فريقنا هنا لمساعدتك.
billing.payment_title|Finaliser mon abonnement|إتمام الاشتراك
billing.cardholder|Nom sur la carte|الاسم على البطاقة
billing.email|E-mail de facturation|بريد الفواتير الإلكتروني
billing.address|Adresse de facturation (facultatif)|عنوان الفواتير (اختياري)
billing.secure|Paiement sécurisé · Vos données sont protégées|دفع آمن · بياناتك محمية
billing.confirm|Confirmer et payer|تأكيد ودفع
billing.manage_note|Vous pourrez gérer votre abonnement depuis Paramètres.|يمكنك إدارة اشتراكك من الإعدادات.
billing.simulated|Paiement simulé. Aucun débit.|دفع تجريبي. لن يُخصم أي مبلغ.
billing.plan|Abonnement|الاشتراك
billing.card|Carte de test|بطاقة اختبار
billing.card_number|Numéro de carte|رقم البطاقة
billing.expiry|Expiration|تاريخ الانتهاء
billing.pay|Payer|ادفعوا
billing.unavailable|Le paiement en ligne est indisponible pour le moment.|الدفع الإلكتروني غير متاح حالياً.
billing.conflict|Vérifiez que vos zones, leurs tailles et vos paramètres d’alerte respectent les limites de cette offre.|تحقّقوا من أن مناطقكم وأحجامها وإعدادات التنبيه توافق حدود هذا العرض.
billing.receipt|Abonnement activé|تم تفعيل الاشتراك
billing.invoice|Numéro de facture|رقم الفاتورة
billing.renews|Fin de la période en cours|نهاية الفترة الحالية
billing.cancel|Résilier l’abonnement|إلغاء الاشتراك
billing.cancel_detail|La résiliation ferme immédiatement l’accès au suivi de vos zones.|يؤدي الإلغاء إلى إغلاق الوصول إلى متابعة مناطقكم فوراً.
billing.cancelled|Votre abonnement est résilié.|تم إلغاء اشتراككم.
library.intro|Retrouvez vos rapports de site et suivez vos demandes.|اطّلع على تقارير المواقع وتابع طلباتك.
library.all|Tous|الكل
library.ready|Disponibles|متاحة
library.search|Rechercher un site|البحث عن موقع
library.periods|Toutes les périodes|كل الفترات
library.recent|Plus récents|الأحدث
library.old|Plus anciens|الأقدم
library.sort|Trier par date de demande|ترتيب حسب تاريخ الطلب
library.site|Site|الموقع
library.period|Période étudiée|فترة الدراسة
library.date|Date de demande|تاريخ الطلب
library.status|Statut|الحالة
library.actions|Actions|الإجراءات
library.preview|Aperçu du PDF|معاينة التقرير
library.none|Aucun rapport ne correspond à votre recherche.|لا توجد تقارير مطابقة لبحثك.
library.plural|rapports|تقارير
library.single|rapport|تقرير
dash.reports|Mes rapports|تقاريري
dash.sites|Rapports de site|تقارير المواقع
dash.all|Tout voir|عرض الكل
dash.available|Disponible|متاح
dash.progress|En préparation|قيد الإعداد
dash.download|Télécharger le PDF|تحميل ملف PDF
dash.no_reports|Vos rapports apparaîtront ici dès leur mise en préparation.|ستظهر تقاريرك هنا عند بدء إعدادها.
dash.priority|Alerte|تنبيه
zones.intro|Gérez vos zones de surveillance et leurs alertes.|أدر مناطق المراقبة وتنبيهاتها.
zones.search|Rechercher une zone|البحث عن منطقة
zones.all|Tous les statuts|كل الحالات
zones.list|Vue liste|عرض القائمة
zones.grid|Vue grille|عرض الشبكة
zones.dimensions|Dimensions|الأبعاد
zones.state|État actuel|الحالة الحالية
zones.locate|Localiser sur la carte|تحديد على الخريطة
zones.none|Aucune zone ne correspond à votre recherche.|لا توجد منطقة مطابقة لبحثك.
zones.count|zones suivies|مناطق متابَعة
zones.one|zone suivie|منطقة متابَعة
zones.failed|Impossible de modifier les alertes. Réessayez.|تعذر تعديل التنبيهات. حاول مجددًا.
zones.demo|Connectez-vous pour créer ou modifier vos propres zones.|سجّل الدخول لإنشاء مناطقك أو تعديلها.
dash.title|Tableau de bord|لوحة التحكم
timeline.intro|Suivez l’évolution de la qualité de l’eau dans vos zones.|تابع تطوّر جودة المياه في مناطقك.
timeline.recent|Relevés récents|القياسات الأخيرة
timeline.date|Date|التاريخ
timeline.state|État|الحالة
timeline.start|Du|من
timeline.end|Au|إلى
timeline.apply|Appliquer|تطبيق
timeline.prev|Page précédente|الصفحة السابقة
timeline.next|Page suivante|الصفحة التالية
timeline.none|Aucun relevé pour ce statut.|لا توجد قياسات لهذه الحالة.
dash.history|Historique|السجل
notes.intro|Consultez les bulletins de surveillance de vos zones.|اطّلع على نشرات مراقبة مناطقك.
notes.recent|Bulletins récents|النشرات الأخيرة
notes.oldest|Bulletins anciens|النشرات الأقدم
notes.observation|Observation|الملاحظة
notes.action|Action recommandée|الإجراء الموصى به
notes.coverage|Couverture utile|التغطية الصالحة
notes.history|Voir l’historique|عرض السجل
notes.empty|Aucun bulletin disponible pour cette sélection.|لا توجد نشرات متاحة لهذا الاختيار.
notes.month|Mois|الشهر
notes.map|Localisation de la zone|موقع المنطقة
notes.high|La chlorophylle dépasse la plage habituelle pour cette période.|يتجاوز الكلوروفيل النطاق المعتاد لهذه الفترة.
notes.normal|La chlorophylle se situe dans la plage habituelle pour cette période.|يقع الكلوروفيل ضمن النطاق المعتاد لهذه الفترة.
dash.bulletins|Bulletins|النشرات
feed.intro|Suivez les alertes de surveillance de vos zones.|تابع تنبيهات المراقبة في مناطقك.
feed.active|Alertes actives|تنبيهات نشطة
feed.watches|Vigilances|حالات يقظة
feed.closed|Alertes résolues|تنبيهات منتهية
feed.resolved|Résolue|منتهية
feed.recent|Alertes récentes|التنبيهات الأخيرة
feed.older|Alertes anciennes|التنبيهات الأقدم
feed.title|Chlorophylle-a élevée|ارتفاع الكلوروفيل أ
feed.monitor|Chlorophylle-a à surveiller|الكلوروفيل أ قيد المراقبة
feed.back|Retour à la normale|عودة إلى الوضع الطبيعي
feed.threshold|Seuil saisonnier dépassé|تجاوز العتبة الموسمية
feed.above|La chlorophylle-a dépasse la plage saisonnière habituelle pour cette zone.|يتجاوز الكلوروفيل أ النطاق الموسمي المعتاد لهذه المنطقة.
feed.check|Une variation du niveau de chlorophylle-a a été signalée pour cette zone.|رُصد تغيّر في مستوى الكلوروفيل أ في هذه المنطقة.
feed.cleared|Une observation ultérieure a confirmé le retour à la normale.|أكد رصد لاحق عودة الوضع إلى طبيعته.
feed.bulletin|Voir le bulletin|عرض النشرة
feed.mark|Marquer comme lue|وضع علامة مقروء
feed.read|Lue|مقروءة
feed.empty|Aucune alerte pour cette sélection.|لا توجد تنبيهات لهذا الاختيار.
dash.alerts|Alertes|التنبيهات
order.limit|La période ne peut pas dépasser 15 ans.|لا يمكن أن تتجاوز الفترة 15 سنة.
order.requested|Devis demandé|تم طلب عرض السعر
order.failed|Échec de génération|تعذّر إنشاء التقرير
order.waiting|En attente|قيد الانتظار
order.csv|Télécharger le CSV|تحميل ملف CSV
alerts.phone|Numéro WhatsApp avec indicatif pays|رقم واتساب مع رمز الدولة
alerts.number|Saisissez un numéro WhatsApp avec indicatif pays.|أدخل رقم واتساب مع رمز الدولة.
order.title|Commander un rapport|طلب تقرير
order.intro|Choisissez une zone et une période pour obtenir votre rapport personnalisé.|اختر منطقة وفترة للحصول على تقريرك المخصص.
order.area|Zone à analyser|منطقة التحليل
order.new|Nouvelle zone|منطقة جديدة
order.pick|Cliquez sur la carte pour positionner votre zone.|انقر على الخريطة لتحديد موقع منطقتك.
order.size|Côté (km)|طول الضلع (كم)
order.period|Période d’analyse|فترة التحليل
order.six|6 mois|6 أشهر
order.year|1 an|سنة واحدة
order.three|3 ans|3 سنوات
order.custom|Personnalisée|مخصصة
order.from|Du|من
order.to|Au|إلى
order.layers|Indicateurs|المؤشرات
order.chl|Chlorophylle-a|الكلوروفيل أ
order.sst|Température de surface|درجة حرارة السطح
order.spm|Matières en suspension|المواد العالقة
order.summary|Récapitulatif|الملخص
order.range|Période|الفترة
order.format|Format|الصيغة
order.price|Tarif|السعر
order.quote|Sur devis|حسب الطلب
order.once|Paiement unique, sans abonnement.|دفعة واحدة، دون اشتراك.
order.dates|Choisissez une période passée, avec la date de début avant la date de fin.|اختر فترة ماضية يبدأ تاريخها قبل تاريخ الانتهاء.
order.sent|Demande de devis enregistrée. Notre équipe vous répondra par e-mail.|تم تسجيل طلب عرض السعر. سيرد فريقنا عبر البريد الإلكتروني.
order.simulated|Simulation terminée. Aucune demande envoyée.|انتهت المحاكاة. لم يتم إرسال أي طلب.
order.expand|Agrandir ou réduire la carte|تكبير أو تصغير الخريطة
dash.settings|Paramètres|الإعدادات
prefs.intro|Gérez votre compte et vos préférences de surveillance.|أدر حسابك وتفضيلات المراقبة.
prefs.profile|Mon profil|ملفي الشخصي
prefs.notifications|Notifications|الإشعارات
prefs.subscription|Abonnement|الاشتراك
prefs.security|Sécurité|الأمان
prefs.personal|Informations personnelles|المعلومات الشخصية
prefs.photo|Modifier la photo|تغيير الصورة
prefs.photo_error|Choisissez une image JPEG, PNG ou WebP de 5 Mo et 20 mégapixels maximum.|اختر صورة JPEG أو PNG أو WebP بحجم أقصاه 5 ميغابايت و20 ميغابكسل.
prefs.first|Prénom|الاسم الشخصي
prefs.last|Nom|الاسم العائلي
prefs.email|Adresse e-mail|البريد الإلكتروني
prefs.org|Organisation|المؤسسة
prefs.options|Préférences|التفضيلات
prefs.lang|Langue|اللغة
prefs.time|Fuseau horaire|المنطقة الزمنية
prefs.region|Région de surveillance|منطقة المراقبة
prefs.save|Enregistrer les modifications|حفظ التغييرات
dash.plan|Offre {plan}|عرض {plan}
dash.usage|{count} zones sur {limit}|{count} من {limit} مناطق
dash.single|1 zone sur {limit}|منطقة واحدة من {limit}
dash.souss|Souss-Massa, Maroc|سوس ماسة، المغرب
dash.morocco|Maroc|المغرب
dash.demo|Données de démonstration|بيانات تجريبية
dash.updated|Dernière mise à jour le|آخر تحديث في
dash.latest|Dernière observation le|آخر رصد في
dash.quality|Qualité|الجودة
dash.days|{count} j|{count} ي
dash.chl|Chlorophylle-a|الكلوروفيل أ
dash.noalerts|Aucune alerte active|لا توجد تنبيهات نشطة
dash.planmap|Plan|خريطة
dash.menu|Menu|القائمة
action.close|Fermer|إغلاق
dash.intro|Vérifiez les dernières observations de vos zones.|تحقّقوا من أحدث أرصاد مناطقكم.
dash.empty|Ajoutez votre première zone|أضيفوا منطقتكم الأولى
dash.empty_detail|Placez un repère au large de votre exploitation ou saisissez ses coordonnées GPS.|ضعوا علامة قبالة مزرعتكم أو أدخلوا إحداثياتها.
dash.list|Zones suivies|المناطق المتابَعة
dash.limit|Vous avez atteint la limite de votre offre.|بلغتم الحد الأقصى لعرضكم.
dash.map_link|Aller à la carte|انتقلوا إلى الخريطة
status.normal|Normal|عادي
status.watch|Vigilance|يقظة
status.priority|Prélèvement prioritaire|أخذ عينات ذات أولوية
status.nodata|Pas de données récentes|لا توجد بيانات حديثة
status.pending|En préparation|قيد الإعداد
status.insufficient|Historique insuffisant|السجل التاريخي غير كافٍ
advice.normal|Poursuivez votre surveillance habituelle.|تابعوا المراقبة المعتادة.
advice.watch|Surveillez la zone et préparez un prélèvement.|راقبوا المنطقة واستعدوا لأخذ عينة.
advice.priority|Organisez un prélèvement en priorité.|نظّموا أخذ عينة على سبيل الأولوية.
advice.nodata|Consultez la date et le statut de la dernière observation exploitable.|راجعوا تاريخ آخر رصد صالح للاستخدام وحالته.
advice.pending|Le statut sera disponible après le calcul de la référence saisonnière.|ستتوفر الحالة بعد حساب المرجع الموسمي.
advice.insufficient|Cette position dispose de trop peu d’observations pour établir une référence saisonnière.|تتوفر أرصاد قليلة في هذا الموقع لا تكفي لإعداد المرجع الموسمي.
add.intro|Choisissez un site à surveiller et définissez son périmètre.|اختر موقعاً لمراقبته وحدد نطاقه.
add.location|Localisation|الموقع
add.details|Détails de la zone|تفاصيل المنطقة
add.steps|Étapes d’ajout d’une zone|خطوات إضافة منطقة
add.step_location|Localiser la zone|تحديد موقع المنطقة
add.step_setup|Configurer le suivi|إعداد المتابعة
add.location_title|Où se trouve votre zone ?|أين تقع منطقتك؟
add.location_intro|Recherchez un lieu ou sélectionnez son centre sur la carte.|ابحث عن مكان أو حدّد مركزه على الخريطة.
add.search_placeholder|Rechercher une ville, un site ou des coordonnées GPS|ابحث عن مدينة أو موقع أو إحداثيات GPS
add.settings_title|Paramètres de la zone|إعدادات المنطقة
add.maximum|Maximum de votre offre : {maximum} × {maximum} km|الحد الأقصى في خطتك: {maximum} × {maximum} كم
add.center|Centre de la zone|مركز المنطقة
add.alerts_title|Recevoir les alertes|تلقي التنبيهات
add.alerts_detail|Vous serez averti en cas de changement inhabituel.|ستتلقى تنبيهاً عند حدوث تغيير غير معتاد.
add.later|Vous pourrez modifier ces paramètres plus tard.|يمكنك تعديل هذه الإعدادات لاحقاً.
add.dimensions|Dimensions|الأبعاد
add.area|Surface surveillée|المساحة المراقبة
add.alerts|Alertes de surveillance|تنبيهات المراقبة
add.submit|Ajouter cette zone|إضافة هذه المنطقة
add.hint|Déplacez le repère pour ajuster le centre de la zone.|حرّك العلامة لضبط مركز المنطقة.
add.simulated|Simulation terminée. Aucune zone enregistrée.|اكتملت المحاكاة. لم يتم حفظ أي منطقة.
add.empty|Aucun lieu trouvé.|لم يتم العثور على أي مكان.
add.error|Recherche indisponible. Utilisez la carte ou les coordonnées.|البحث غير متاح. استخدم الخريطة أو الإحداثيات.
zone.add|Ajouter une zone|إضافة منطقة
detail.unavailable|Couche indisponible pour cette date.|الطبقة غير متاحة لهذا التاريخ.
detail.events|Proliférations potentielles|ازدهار محتمل للطحالب
detail.latest|Dernière observation|آخر رصد
detail.trend|Évolution de la chlorophylle-a|تطور الكلوروفيل أ
detail.coords|Coordonnées|الإحداثيات
edit.back|Retour à {name}|العودة إلى {name}
edit.intro|Ajustez les paramètres de surveillance de {name}.|اضبط إعدادات مراقبة {name}.
edit.info|Modifier la position ou la taille relance le calcul de la référence saisonnière.|تغيير الموقع أو الحجم يعيد حساب المرجع الموسمي.
zone.edit|Modifier la zone|تعديل المنطقة
zone.name|Nom de la zone|اسم المنطقة
zone.latitude|Latitude|خط العرض
zone.longitude|Longitude|خط الطول
zone.size|Côté du carré|طول ضلع المربع
zone.bounds|Minimum {minimum} km, maximum {maximum} km pour cette offre.|الحد الأدنى {minimum} كم، والحد الأقصى {maximum} كم لهذا العرض.
zone.coords|Saisissez les coordonnées ou placez un repère sur la carte.|أدخلوا الإحداثيات أو ضعوا علامة على الخريطة.
zone.map_hint|Cliquez sur la carte pour placer le repère. Faites-le glisser pour ajuster sa position.|انقروا على الخريطة لوضع العلامة. اسحبوها لتعديل موقعها.
zone.outside|Cette zone sort du secteur couvert.|تقع هذه المنطقة خارج النطاق المغطى.
zone.land|Placez la zone au-dessus de l’eau.|ضعوا المنطقة فوق الماء.
zone.suggestion|Utiliser le point proposé|استخدام الموقع المقترح
zone.edits|Vous avez atteint la limite de déplacements et redimensionnements pour aujourd’hui.|بلغتم حد النقل وتغيير الحجم لهذا اليوم.
zone.reset|Un changement de position ou de taille relance le calcul de la référence saisonnière.|يؤدي تغيير الموقع أو الحجم إلى إعادة حساب المرجع الموسمي.
zone.saved|Zone enregistrée.|تم حفظ المنطقة.
zone.deleted|Zone supprimée.|تم حذف المنطقة.
zone.delete|Supprimer la zone|حذف المنطقة
zone.delete_detail|La zone et son historique seront supprimés de votre compte.|سيتم حذف المنطقة وسجلها من حسابكم.
zone.date|Dernière image claire|آخر صورة واضحة
zone.quality|Couverture exploitable|التغطية الصالحة للاستخدام
zone.chlorophyll|Niveau d’algues|مستوى الطحالب
zone.normal|par rapport à la saison|مقارنة بالمستوى الموسمي
zone.today|Aujourd’hui|اليوم
zone.age|Il y a {days} j|منذ {days} يوم
zone.last_status|Dernier statut observé|آخر حالة مرصودة
zone.bulletin|Bulletin|النشرة
zone.bulletin_empty|Le bulletin paraîtra après une observation exploitable.|ستظهر النشرة بعد توفر رصد صالح للاستخدام.
zone.history|Historique sur 60 jours|سجل 60 يوماً
zone.history_empty|L’historique s’affichera lorsqu’il y aura des observations exploitables.|سيظهر السجل عند توفر أرصاد صالحة للاستخدام.
zone.download|Exporter le CSV|تصدير CSV
zone.data_note|Les nuages peuvent réduire la couverture. Les analyses officielles font foi.|قد تقلل الغيوم التغطية. التحاليل الرسمية هي المرجع.
map.title|Secteur couvert|النطاق المغطى
map.zoom_in|Agrandir|تكبير
map.zoom_out|Réduire|تصغير
map.fit|Recentrer|إعادة التمركز
map.error|Carte indisponible. Vous pouvez utiliser les coordonnées GPS.|الخريطة غير متاحة. يمكنكم استخدام إحداثيات GPS.
setup.title|Configurer le suivi|إعداد المتابعة
setup.first|Première zone|المنطقة الأولى
setup.channels|Canaux d’alerte|قنوات التنبيه
setup.test|Alerte test|تنبيه اختباري
setup.finish|Ouvrir mes zones|فتح مناطقي
setup.resume|Reprendre la configuration|استئناف الإعداد
alerts.choose|Canaux de réception|قنوات الاستلام
alerts.language|Langue des alertes|لغة التنبيهات
alerts.single|Sélectionnez un canal avec l’offre Essentiel.|اختاروا قناة واحدة مع عرض Essentiel.
alerts.saved|Préférences enregistrées.|تم حفظ التفضيلات.
alerts.email|E-mail|البريد الإلكتروني
alerts.recipients|Destinataires e-mail|مستلمو البريد الإلكتروني
alerts.add|Ajouter un destinataire|إضافة مستلم
alerts.duplicate|Cette adresse reçoit déjà les alertes.|يتلقى هذا العنوان التنبيهات بالفعل.
alerts.cap|La limite de destinataires de votre offre est atteinte.|بلغتم حد المستلمين في عرضكم.
alerts.link|Connecter Telegram|ربط تيليغرام
alerts.linked|Telegram est connecté.|تيليغرام متصل.
alerts.telegram_hint|Ouvrez le bot Telegram et envoyez-lui cette commande.|افتحوا بوت تيليغرام وأرسلوا له هذا الأمر.
alerts.test|Envoyer une alerte test|إرسال تنبيه اختباري
alerts.test_detail|Le test utilise les canaux enregistrés pour votre compte.|يستخدم الاختبار القنوات المحفوظة في حسابكم.
alerts.wait|Attendez une minute avant de réessayer.|انتظروا دقيقة قبل المحاولة من جديد.
alerts.sent|Envoyé|تم الإرسال
alerts.unavailable|Canal indisponible|القناة غير متاحة
alerts.failed|Envoi impossible|تعذّر الإرسال
alerts.test_subject|Alerte test AlgaSat|تنبيه اختباري من AlgaSat
alerts.test_body|Cette alerte vérifie la réception de vos notifications AlgaSat.|يختبر هذا التنبيه استلام إشعارات AlgaSat.
alerts.optout|Se désinscrire des alertes e-mail|إلغاء الاشتراك في تنبيهات البريد الإلكتروني
alerts.optout_detail|Confirmez pour retirer cette adresse de la liste des destinataires.|أكّدوا لإزالة هذا البريد من قائمة المستلمين.
alerts.optout_done|Cette adresse a été retirée des alertes.|تمت إزالة هذا البريد من التنبيهات.
account.inactive|Votre compte n’a pas d’abonnement actif.|لا يوجد اشتراك نشط في حسابكم.
account.preferences|Préférences d’alerte|تفضيلات التنبيه
account.change|Changer d’offre|تغيير العرض
health.title|État de la collecte|حالة جمع البيانات
health.last|Dernière collecte réussie|آخر جمع ناجح
health.empty|Aucune collecte réussie enregistrée.|لم تُسجّل أي عملية جمع ناجحة.
error.404|Page introuvable|الصفحة غير موجودة
error.403|Accès refusé|الدخول مرفوض
error.500|Un problème est survenu. Réessayez dans un instant.|حدثت مشكلة. حاولوا مجدداً بعد قليل.
error.required|Choisissez une offre active pour accéder au suivi.|اختاروا اشتراكاً نشطاً لفتح المتابعة.
footer.decision|Outil d’aide à la décision. Les analyses officielles font foi.|أداة للمساعدة على اتخاذ القرار. التحاليل الرسمية هي المرجع.
footer.legal|Les données du compte servent à gérer votre accès, vos zones et vos alertes.|تُستخدم بيانات الحساب لإدارة دخولكم ومناطقكم وتنبيهاتكم.
""".strip().splitlines())
}


def tr(language, key, **values):
    pair = COPY.get(key)
    return pair[language == "ar"].format(**values) if pair else key


class Language:
    def __init__(self, response):
        self.response = response

    def __call__(self, request):
        request.workspace = getattr(request.user, "workspace", None) if request.user.is_authenticated else None
        request.plan = active_plan(request.workspace)
        request.language = request.session.get("lang", request.workspace.language if request.workspace else "fr")
        with translation.override(request.language):
            return self.response(request)


def context(request):
    return {
        "lang": request.language, "active_plan": request.plan, "workspace": request.workspace,
        "contact": settings.CONTACT_EMAIL, "operator": settings.PUBLIC_OPERATOR, "simulated": settings.PAYMENT_MODE == "simulated",
        "telegram_bot": settings.TELEGRAM_BOT,
    }
