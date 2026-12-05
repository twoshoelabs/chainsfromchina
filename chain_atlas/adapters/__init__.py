"""
Adapter registry. Add a module per chain and list it in REGISTRY.

Scope, and it is a judgement this project makes explicitly: China-origin chains,
collected market by market. The archive began with the United States and the map still reads
only US rows, but one adapter covers one market — MINISO's US and UAE estates are published by
different sites in different shapes, so they are two adapters and two chain_ids, never one.

A chain earns a place on this roster by TRADING in a market the project covers — never by being
convenient to collect. Chains with no usable locator stay here as disabled adapters carrying the
reason, so `status` shows the shape of the category rather than the shape of what happened to be
scrapable. Yang's Braised Chicken has been in America since 2017 and is the clearest case: eight
years of trading, no locator, and it would have been invisible under any other rule. Taiwanese and Hong Kong brands (Tiger Sugar, The Alley,
Gong Cha) are a different and earlier wave and are not in scope; Asian grocers such as
99 Ranch and H Mart sell Chinese products but are not Chinese chains, and including them
would answer a question nobody asked.
"""
from .base import Adapter, StoreRecord
from .mixue import MixueAdapter
from .chagee import ChageeAdapter
from .luckin import LuckinAdapter
from .miniso import MinisoAdapter
from .miniso_ae import MinisoUAEAdapter
from .haidilao_us import HaidilaoUSAdapter
from .popmart import PopMartUSAdapter
from .xiaolongkan import XiaolongkanAdapter
from .liuyishou import LiuyishouAdapter
from .happylamb import HappyLambAdapter
from .aunteajenny import AunteaJennyAdapter
from .mollytea import MollyTeaAdapter
from .moge import MogeTeeAdapter
from .stubs import (HeyteaAdapter, CottiAdapter,
                    TaiErAdapter, ChaPandaAdapter, NaixueAdapter, JueweiAdapter,
                    YangguofuAdapter, FishWithYouAdapter, ZhangliangAdapter, ChahaloAdapter,
                    LelechaAdapter, NonggengjiAdapter, BaosPastryAdapter, TopToyAdapter,
                    Toys52Adapter, DezhuangAdapter, MeizhouDongpoAdapter, ShudaxiaAdapter,
                    XibeiAdapter, GrandmasHomeAdapter, XijiadeAdapter, MalubianbianAdapter,
                    FeidachuAdapter, DalongyiAdapter, ShuyiAdapter, MoreYogurtAdapter,
                    AntaAdapter, UrbanRevivoAdapter, JnbyAdapter, MeilleurMomentAdapter,
                    WallaceAdapter, ZhengxinAdapter, BingzAdapter, TeapulseAdapter,
                    MakkeeAdapter, DusuAdapter, NanshanAdapter, JuqiAdapter, LeebaiAdapter, QuanjudeAdapter, MamaxitaAdapter, ShanchengLameiziAdapter,
                    BingxueAdapter, WalaidaAdapter, JibeichuanAdapter, BabakehouseAdapter,
                    ChicjocAdapter, DreameAdapter, ShowminihotpotAdapter, RolifeAdapter,
                    NanhotpotAdapter, HuaxiaoxiaoAdapter, ZhoumapoAdapter, LittleSheepAdapter,
                    YaoyaoAdapter, YogostAdapter, XimivogueAdapter, DerucciAdapter,
                    MogouyanAdapter, RbteaAdapter, TenSecondsAdapter,
                    EpyayingAdapter, YoyosoAdapter, ChubbySkewersAdapter,
                    TanghuoKungfuAdapter, DaguAdapter, VevorAdapter, ZiyanAdapter,
                    DolarShopAdapter, XiangTianXiaAdapter, LaoMaTouAdapter,
                    MengziyuanAdapter, BenGongAdapter, LaoFengXiangAdapter,
                    FiobocAdapter, OppeinAdapter, DjiAdapter, BalabalaAdapter,
                    TongRenTangAdapter, VivaiaAdapter, SmfkAdapter, ChanBaiMeiAdapter,
                    SingChoiKeeAdapter, OlightAdapter, TaningAdapter,
                    FengXiaoZhangAdapter, Insta360Adapter, PingSisterAdapter)

REGISTRY: list[Adapter] = [
    MixueAdapter(),     # validated live 21 Sep 2026; 27 stores (10 open, 17 coming soon), 1 request
    ChageeAdapter(),    # validated live 21 Sep 2026; 11 stores with published coordinates, 1 request
    LuckinAdapter(),    # validated live 21 Sep 2026; 22 stores, no coordinates, 1 request
    MinisoAdapter(),    # validated live 21 Sep 2026; 462 CMS rows -> ~425 stores, 2 requests
    MinisoUAEAdapter(), # validated live 21 Sep 2026; first non-US market, 7 emirate pages
    HaidilaoUSAdapter(),# validated live 21 Sep 2026; 15 US restaurants with coordinates
    PopMartUSAdapter(), # validated live 21 Sep 2026; 182 US stores from the app API
    HeyteaAdapter(),    # blocked — see stubs.py
    CottiAdapter(),     # blocked — see stubs.py
    # YangsAdapter() removed 2026-12-05: Yang's Braised Chicken Rice EXITED the US (all known US
    # restaurants closed; last, Tustin, reconfirmed 5 Dec 2026). Recorded in pro/closings.json and the
    # Global register; class kept in stubs.py as history. Re-register only if it re-enters the US.
    TaiErAdapter(),     # in the US, parent discloses counts — see stubs.py
    ChaPandaAdapter(),  # entered the US Aug 2025 — see stubs.py
    NaixueAdapter(),    # US entry reported — see stubs.py
    JueweiAdapter(),    # trades as Juewei Yabo in the US — see stubs.py
    YangguofuAdapter(), # registered US franchisor; roster from its FDD — see stubs.py
    FishWithYouAdapter(), # 鱼你在一起; found in the registry sweep — see stubs.py
    ZhangliangAdapter(), # malatang 张亮麻辣烫; 42 NA outlets claimed — see stubs.py
    ChahaloAdapter(), # premium tea 茶话弄 (Xi'an); recent US entry — see stubs.py
    LelechaAdapter(), # premium tea 乐乐茶 (Shanghai); private site — see stubs.py
    NonggengjiAdapter(), # Hunan 农耕记 (Shenzhen); Flushing + Rockville — see stubs.py
    BaosPastryAdapter(), # bakery 鲍师傅 (Beijing); Flushing — see stubs.py
    TopToyAdapter(), # art-toy TOP TOY (MINISO Group); Times Square — see stubs.py
    Toys52Adapter(), # blind-box 52TOYS (Beijing); Georgia — see stubs.py
    DezhuangAdapter(), # Chongqing hot pot 德庄; NYC + Bellevue — see stubs.py
    MeizhouDongpoAdapter(), # Sichuan 眉州东坡 (Beijing); LA since 2013 — see stubs.py
    ShudaxiaAdapter(), # Chengdu hot pot 蜀大侠 (Xiaolongkan group); Boston — see stubs.py
    XibeiAdapter(), # Northwestern 西贝莜面村; 4 SoCal outlets — see stubs.py
    GrandmasHomeAdapter(), # Hangzhou 外婆家; Manhattan — see stubs.py
    XijiadeAdapter(), # dumplings 喜家德 / Dumpling Xi; NYC — see stubs.py
    MalubianbianAdapter(), # skewer hotpot 马路边边; Orlando (churned) — see stubs.py
    FeidachuAdapter(), # Hunan 费大厨 / Chef Fei; San Diego (opened Sep 2026) — see stubs.py
    DalongyiAdapter(), # Chengdu hot pot 大龙燚; LIC + Boston — see stubs.py
    ShuyiAdapter(), # Chengdu tea 书亦烧仙草; VA + Bay Area — see stubs.py
    MoreYogurtAdapter(), # yogurt 茉酸奶 / More Yogurt; Tustin CA — see stubs.py
    AntaAdapter(), # sportswear 安踏; Beverly Hills flagship — see stubs.py
    UrbanRevivoAdapter(), # fast fashion UR; SoHo NYC flagship — see stubs.py
    JnbyAdapter(), # designer 江南布衣 / AGoodFun; SF + Seattle — see stubs.py
    MeilleurMomentAdapter(), # womenswear 伊芙丽 / Meilleur Moment; SoHo NYC — see stubs.py
    WallaceAdapter(), # fast food 华莱士 / Wallace Chicken; Walnut + West Covina CA — see stubs.py
    ZhengxinAdapter(), # fried chicken 正新鸡排 / Zhengxin Chicken Steak; CA + NYC — see stubs.py
    # HiBakeAdapter() removed 2026-12-05: Hi Bake EXITED the US (its only store, Beverly Hills, closed);
    # recorded in pro/closings.json + the register declaration; class kept in stubs.py as history.
    BingzAdapter(), # roujiamo fast food 西少爷 / Bingz Crispy 'Wich (Beijing); San Gabriel CA — see stubs.py
    TeapulseAdapter(), # grass-jelly tea 悸动烧仙草 / Teapulse (Shanghai); ~7 NYC outlets, Wix locator — see stubs.py
    MakkeeAdapter(), # dessert soups 麦记牛奶 / Makkee Dessert (Huzhou); CA/NY/WA, Chowbus only — see stubs.py
    DusuAdapter(), # bakery 读酥世家 / Dusu Bakery (Shanghai); shop-in-shop in Temple City CA — see stubs.py
    NanshanAdapter(), # Shenzhen hot pot 南山·熊猫烫火锅 / Nanshan Hot Pot; NY Flushing + Bayside — see stubs.py
    JuqiAdapter(), # Beijing home-style 局气 / JUQI; Tangram Flushing — see stubs.py
    LeebaiAdapter(), # Chengdu buns/noodles 李与白 / Lee & Bai; NY/CA/NJ — see stubs.py
    QuanjudeAdapter(), # Beijing roast duck 全聚德 / iDEN; NYC flagship — see stubs.py
    MamaxitaAdapter(), # Shenyang Chinese-Korean BBQ 西塔老太太 / Mama Xita; Bellevue WA — see stubs.py
    ShanchengLameiziAdapter(), # Chongqing hot pot 山城辣妹子 / Shancheng Lameizi; SoCal + SD — see stubs.py
    BingxueAdapter(), # Shandong tea & ice cream 冰雪时光 / BINGXUE; first US store Davis CA (2 Oct 2026) — see stubs.py
    WalaidaAdapter(), # Hunan bullfrog restaurant 蛙来哒 / WALAIDA; Flushing NY outlet (confirmed 14 Oct 2026) — see stubs.py
    JibeichuanAdapter(), # Hangzhou rice-noodle chain 季北川 / JiBeiChuan; NYC (3) + San Leandro CA (14 Oct 2026) — see stubs.py
    BabakehouseAdapter(), # Yunnan bakery BA / BON APPÉTIT; Bellevue WA NA flagship (14 Oct 2026); Dubai in register — see stubs.py
    ChicjocAdapter(), # Shanghai womenswear CHICJOC (玖赐); Fashion Island + Beverly Center CA (14 Oct 2026); Paris in register — see stubs.py
    DreameAdapter(), # Suzhou smart-home electronics 追觅 / DREAME; US retail chain (3 CA + NJ) (14 Oct 2026) — see stubs.py
    ShowminihotpotAdapter(), # Harbin malatang 秀海福 / Show Mini Hot Pot; Richardson TX open, Flushing NY uncertain (14 Oct 2026) — see stubs.py
    RolifeAdapter(), # Suzhou IP-toy/lifestyle 若来 / Rolife (Robotime); ~12 US stores, 7 states (14 Oct 2026) — see stubs.py
    NanhotpotAdapter(), # Chongqing hotpot 楠火锅 / Nan Hotpot; Bellevue WA + Plano TX (14 Oct 2026) — see stubs.py
    HuaxiaoxiaoAdapter(), # Xinjiang fried rice noodles 花小小 / Hwa ShooShoo (Beijing 四有青年); overseas-first store Flushing NY Tangram (Feb 2025) — see stubs.py
    ZhoumapoAdapter(), # Sichuan stir-fry 周麻婆 / Zhoumapo (Mrs. Zhou, Fuzhou Fujian); first US store Times Square NYC (lease Jan 2025) — see stubs.py
    LittleSheepAdapter(), # Inner Mongolia hotpot 小肥羊 / Little Sheep (Yum China); US re-entry at American Dream NJ (2026) — see stubs.py
    YaoyaoAdapter(), # Shenzhen Sichuan pickled-fish 姚姚酸菜鱼 / YAOYAO; 3 US outlets (Chicago Michelin Bib + San Leandro + San Bruno CA) (18 Oct 2026) — see stubs.py
    YogostAdapter(), # Shenzhen yogurt-drink 我是酸奶君 / Hey! I am Yogost; US anchor American Dream NJ (now open) + CA/Boston leads (18 Oct 2026) — see stubs.py
    XimivogueAdapter(), # Guangzhou Miniso-style variety retailer XIMIVOGUE (markets as Korean); 4 US outlets GA/IL/FL (18 Oct 2026) — see stubs.py
    DerucciAdapter(), # Dongguan premium mattress/bedding chain DeRUCCI 慕思 (markets as European-designer); US showrooms Flushing NY + Arcadia CA (18 Oct 2026) — see stubs.py
    MogouyanAdapter(), # Lanzhou hand-pulled beef-noodle chain Mogouyan; first US store at Mall of America (18 Oct 2026) — see stubs.py
    RbteaAdapter(), # China-born-and-built bubble-tea chain R&B Tea (founders Rex & Bruce, first store Suzhou 2006); 40 US stores CA/TX/AZ/MI/SC/NC (19 Oct 2026) — see stubs.py
    TenSecondsAdapter(), # China-origin Yunnan 过桥米线 chain Ten Seconds / 十秒到 / ShiMiaoDao (HQ Hangzhou); ~39 US stores / 18 states, found via SGV malatang Maps scan (19 Oct 2026) — see stubs.py
    EpyayingAdapter(), # Jiaxing/Zhejiang high-end womenswear EP YAYING 雅莹 (~800 China stores); first US store American Dream NJ, Dec 2022 (6 Nov 2026) — see stubs.py
    YoyosoAdapter(), # Yiwu Miniso-style variety retailer YOYOSO 韩尚优品 (markets as Korean); US American Dream NJ + Lincoln Rd Miami (6 Nov 2026) — see stubs.py
    ChubbySkewersAdapter(), # China-origin 东北 BBQ-skewer chain 幸福小串 / 地摊小炉子 (Chengdu); US arm "Chubby Skewers" via Chubby Group, 7 open outlets (6 states), tracked via complete-roster sighting (12 Nov 2026) — see stubs.py
    TanghuoKungfuAdapter(), # China-origin malatang 麻辣烫 franchise chain 汤火功夫 (Harbin, 2008); US "Tang Huo Kung Fu" — 2 confirmed (LA + Flushing), tracked via sightings — see stubs.py
    DaguAdapter(), # China-origin Yunnan 过桥米线 chain 大鼓米线 (Shanghai, 2010); US = fragmented regional operators, 6 confirmed, tracked via sightings — see stubs.py
    VevorAdapter(), # China-based Shanghai e-commerce wholesaler (tools/home-improvement); 1 US flagship (Houston, Mar 2026); MONITORING-ONLY, NOT counted (owner 14 Nov 2026) — see stubs.py
    ZiyanAdapter(), # China-origin 卤味 braised-deli chain 紫燕百味鸡 (Shanghai, SSE 603057); US 2025 — 3 NY-metro (Flushing/Manhattan/Jersey City), tracked via sightings — see stubs.py
    DolarShopAdapter(), # China-origin premium hot pot 豆捞坊 (Shanghai 2004, ~160+ China stores); US company-operated — Manhattan + Bellevue WA, tracked via sightings — see stubs.py
    XiangTianXiaAdapter(), # China-origin Sichuan hot pot 香天下 / Xiang Hotpot (from 金川火锅 2003, ~600-700 stores worldwide); US — Brooklyn NY (Flushing closed), tracked via sightings — see stubs.py
    LaoMaTouAdapter(), # China-origin Sichuan hot pot 老码头 / Lao Ma Tou (Chengdu 2001); US — Rowland Heights + Irvine CA, Bellevue WA, tracked via sightings — see stubs.py
    MengziyuanAdapter(), # China-origin Yunnan rice-noodle 蒙自源 / Meet Rice Noodle (Dongguan 2001, ~1,000+ stores); US — Fremont CA (Fairfax VA closed), Canada Metro Vancouver, tracked via sightings — see stubs.py
    BenGongAdapter(), # China-origin new-Chinese-style tea 本宫的茶 / BenGong's Tea (Guangzhou 2015, global franchise 2018); US franchisees MD/VA/CA/NC/TX/FL, Japan abroad, tracked via sightings — see stubs.py
    LaoFengXiangAdapter(), # China-origin heritage jewelry 老凤祥 / Lao Feng Xiang (Shanghai 1848, SSE 600612); US — Fifth Ave NYC flagship, Australia+Canada abroad, tracked via sightings — see stubs.py
    TongRenTangAdapter(), # China-origin TCM pharmacy 北京同仁堂 / Beijing Tong Ren Tang (Beijing 1669, state-owned, SSE 600085/HKEX 3613); US — 3 storefronts (Flushing+Brooklyn NY, Temple City CA), SF clinic uncertain, Canada abroad, tracked via sightings — see stubs.py
    FiobocAdapter(), # China-origin DTC fast-fashion Fioboc / 菲奥博克 (Guangzhou Jiale); 'DTC-to-US-physical' breed — 3 CA mall stores, tracked via sightings — see stubs.py
    VivaiaAdapter(), # China-incubated DTC footwear VIVAIA (Starlink, Shenzhen); 'DTC-to-US-physical' Brand-Flagship breed — 5 US stores, tracked via sightings — see stubs.py
    OppeinAdapter(), # China-origin cabinetry manufacturer 欧派家居 / OPPEIN (Guangzhou 1994, SSE 603833); Brand Flagship — 2 US design showrooms (Paramus NJ + San Jose CA), tracked via sightings — see stubs.py
    DjiAdapter(), # China-origin drone/imaging maker 大疆 / DJI (Shenzhen 2006); Brand Flagship — Fifth Ave NYC flagship, tracked via sightings — see stubs.py
    BalabalaAdapter(), # Balabala 巴拉巴拉 kidswear (Semir Group 森马服饰, SZSE 002563); chain_id `balabala`, parent Semir — first US store Stoneridge/Pleasanton CA, tracked via sightings — see stubs.py
    SmfkAdapter(), # Beijing contemporary-fashion label SMFK (founded 2016, ~50 China stores); single US store Westfield Century City LA, tracked via sightings; Sydney + Richmond BC in register — see stubs.py
    ChanBaiMeiAdapter(), # China-origin candied-hawthorn chain 馋百妹/馋白妹 (冰糖葫芦/山楂); US Flushing head store + mall counters CA/NV/PA/FL/NJ, tracked via sightings; China (Guangzhou) + Germany abroad — see stubs.py
    SingChoiKeeAdapter(), # China-origin (Fujian/Fuzhou 2010) HK-style café chain 星财记/Sing Choi Kee (港餐/冰室); US=3 (Flushing/Tangram, Palisades Center NY, Malden MA), tracked via sightings — see stubs.py
    OlightAdapter(), # China-origin flashlight/EDC maker Olight 傲雷 (Shenzhen 2007); Brand Flagship — Las Vegas 'flashlight experience store' flagship (Sep 2024), tracked via sightings — see stubs.py
    TaningAdapter(), # China-origin Guangzhou lemon-tea chain 挞柠/TANING (2017, 手打柠檬茶; brand claims 1,000+ stores); US=3 (Flushing + Brooklyn NY, Sunnyvale CA), tracked via sightings — see stubs.py
    FengXiaoZhangAdapter(), # China-origin Sichuan hotpot 冯校长老火锅 / Feng Hotpot (Chengdu Taikoo Li, Mar 2023; press says 400+ stores); US=5 (Sunnyvale + Rowland Heights CA, Philadelphia PA, Rockville MD, Long Island City NY); Singapore + Taipei abroad, tracked via sightings — see stubs.py
    Insta360Adapter(), # China-origin camera maker Insta360 影石 (Shenzhen 2015); Brand Flagship — Times Square flagship (1515 Broadway, 19 Sep 2026); listed, not in the outlet count; tracked via sightings — see stubs.py
    PingSisterAdapter(), # China-origin Chongqing hotpot 萍姐火锅 / Ping Sister (2021; ~192 stores Dec 2023); US first store coming soon at 36-36 Prince St, Flushing NY (late Dec 2026) — page before count; held as an uncertain sighting — see stubs.py
    XiaolongkanAdapter(), # collected daily from shooloongkan.us/locations — see xiaolongkan.py
    LiuyishouAdapter(), # collected daily from liuyishouna.com per-city pages — see liuyishou.py
    HappyLambAdapter(), # collected daily from happylambhotpot.com/locations US list — see happylamb.py
    AunteaJennyAdapter(), # collected daily from aunteajenny.us CMS feed — see aunteajenny.py
    MollyTeaAdapter(), # collected daily from usa.mollytea.com ASL feed (US rows) — see mollytea.py
    MogeTeeAdapter(), # collected daily from mogeteeusa.com Wix state pages (愿茶) — see moge.py
]


def by_id(chain_id: str) -> Adapter | None:
    """
    name:      by_id
    purpose:   Look an adapter up by its chain_id.
    arguments: chain_id
    returns:   Adapter or None
    effects:   None
    other:     —
    """
    return next((a for a in REGISTRY if a.chain_id == chain_id), None)
