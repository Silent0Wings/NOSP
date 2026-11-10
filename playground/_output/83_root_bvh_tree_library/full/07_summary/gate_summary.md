# 83_root_bvh_tree_library - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median traversal time of the per-view pick from a library of 8 joined trees chosen on training views only / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index, with every arm traced from its own copy of its tree and two arms of one tree never timed back to back. An A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_root_bvh_tree_library.md section 2).

The gated arm is `lib8`: the pick from a library of at most 8 joined trees plus plain bvh-index. Below 1 is better. A tree shared by two arms on a view is timed once.

| mesh | lib8/SAH | CI upper | lib8/plain | CI upper | A/A ratio | A/A half-width | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| bunny | 0.9798 | 0.9820 | 0.9808 | 0.9849 | 1.0005 | 0.129 % | pass |
| dragon_res4 | 0.9772 | 0.9801 | 0.9881 | 0.9900 | 1.0003 | 0.115 % | pass |
| dragon_res3 | 0.9862 | 0.9889 | 0.9968 | 0.9995 | 1.0011 | 0.158 % | pass |
| crytek_sponza | 0.8147 | 0.8184 | 0.9668 | 0.9706 | 1.0006 | 0.206 % | pass |

## Every arm against the default SAH (reported, not gated)

Time ratio, with the upper end of its 95 % CI in brackets.

| mesh | role | category | pick | lib4 | lib8 | lib16 | A/A |
|---|---|---|---:|---:|---:|---:|---|
| bunny | gated | idea-80-mesh | 0.9816 (0.9835) | 0.9810 (0.9835) | 0.9798 (0.9820) | 0.9808 (0.9828) | ok |
| dragon_res4 | gated | idea-80-mesh | 0.9771 (0.9799) | 0.9771 (0.9800) | 0.9772 (0.9801) | 0.9773 (0.9801) | ok |
| dragon_res3 | gated | idea-80-mesh | 0.9854 (0.9884) | 0.9849 (0.9876) | 0.9862 (0.9889) | 0.9851 (0.9881) | ok |
| crytek_sponza | gated | idea-80-mesh | 0.8147 (0.8185) | 0.8147 (0.8184) | 0.8147 (0.8184) | 0.8147 (0.8184) | ok |
| high_depth_complexity | reported | test-mesh | 0.9540 (0.9623) | 0.9588 (0.9678) | 0.9672 (0.9740) | 0.9518 (0.9612) | ok |
| lowpoly_9750bf6006a340988972e718f2c262f7 | reported | lowpoly | 0.9775 (0.9841) | 0.9787 (0.9854) | 0.9784 (0.9853) | 0.9775 (0.9841) | ok |
| curved_torus | reported | test-mesh | 0.9547 (0.9573) | 0.9562 (0.9580) | 0.9547 (0.9573) | 0.9547 (0.9573) | ok |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | reported | lowpoly | 0.9828 (0.9886) | 0.9825 (0.9884) | 0.9827 (0.9884) | 0.9828 (0.9886) | ok |
| suzane_lvl_1 | reported | test-mesh | 0.9623 (0.9686) | 0.9728 (0.9781) | 0.9630 (0.9685) | 0.9639 (0.9703) | ok |
| thin_de99909c8ede482dbd0e081936c97247 | reported | thin | 0.9248 (0.9307) | 0.9348 (0.9449) | 0.9329 (0.9434) | 0.9248 (0.9307) | ok |
| lowpoly_c789ae2785584256873929f3fd2621a2 | reported | lowpoly | 0.9776 (0.9800) | 0.9794 (0.9826) | 0.9775 (0.9799) | 0.9775 (0.9800) | ok |
| clutter_1060361948a049489e30ecfd98d0fcb0 | reported | clutter | 0.8966 (0.9064) | 0.9004 (0.9095) | 0.9008 (0.9100) | 0.8970 (0.9066) | ok |
| uneven_detail_scene | reported | generated | 0.9535 (0.9566) | 0.9535 (0.9566) | 0.9535 (0.9566) | 0.9535 (0.9566) | FAILED |
| thin_718f759b61924936997ef0dc0ba0d7a2 | reported | thin | 0.9673 (0.9700) | 0.9680 (0.9704) | 0.9684 (0.9707) | 0.9677 (0.9705) | ok |
| architecture_d541383370f147bfbbd4930152b15c14 | reported | architecture | 0.7787 (0.7821) | 0.7783 (0.7817) | 0.7786 (0.7821) | 0.7787 (0.7821) | ok |
| interior_64566aa3646e4b5e87ec45e7e2775def | reported | interior | 0.9561 (0.9661) | 0.9561 (0.9662) | 0.9561 (0.9661) | 0.9561 (0.9661) | FAILED |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | reported | organic | 0.9499 (0.9541) | 0.9526 (0.9567) | 0.9482 (0.9524) | 0.9499 (0.9541) | ok |
| interior_e6113364a9ce4495876a15af3e021606 | reported | interior | 0.9502 (0.9532) | 0.9500 (0.9530) | 0.9502 (0.9532) | 0.9502 (0.9532) | ok |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | reported | clutter | 0.9619 (0.9644) | 0.9620 (0.9644) | 0.9620 (0.9644) | 0.9619 (0.9644) | ok |
| clutter_ddc4513b011945ca996952bd1ff3204a | reported | clutter | 0.7392 (0.7446) | 0.7438 (0.7503) | 0.7388 (0.7448) | 0.7412 (0.7475) | ok |
| organic_fa01dd548d3e4164bce483005d5c1f49 | reported | organic | 0.9334 (0.9386) | 0.9356 (0.9409) | 0.9357 (0.9411) | 0.9334 (0.9386) | ok |
| interior_8160094ef724462d80ad46660461f5d1 | reported | interior | 0.8237 (0.8338) | 0.8227 (0.8324) | 0.8227 (0.8321) | 0.8237 (0.8338) | ok |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | reported | architecture | 0.9608 (0.9648) | 0.9604 (0.9647) | 0.9605 (0.9645) | 0.9607 (0.9648) | FAILED |
| architecture_870f1367c3bd4f5fb2256513cd40402f | reported | architecture | 0.9078 (0.9127) | 0.9047 (0.9094) | 0.9076 (0.9122) | 0.9074 (0.9120) | ok |
| thin_5c833c5c09034a46b928f6fbef3f9999 | reported | thin | 0.9680 (0.9707) | 0.9734 (0.9763) | 0.9727 (0.9755) | 0.9686 (0.9716) | ok |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | reported | interior | 0.9029 (0.9156) | 0.9478 (0.9559) | 0.9198 (0.9308) | 0.8953 (0.9082) | ok |
| clutter_17364d5099134979b6e54df14195d851 | reported | clutter | 0.8247 (0.8388) | 0.8247 (0.8388) | 0.8247 (0.8388) | 0.8247 (0.8388) | ok |
| thin_84d49dc0a9214b17ad48eda985f80dea | reported | thin | 0.9722 (0.9761) | 0.9701 (0.9740) | 0.9714 (0.9755) | 0.9721 (0.9761) | ok |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | reported | architecture | 0.1360 (0.1421) | 0.1360 (0.1421) | 0.1360 (0.1421) | 0.1360 (0.1421) | ok |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | reported | organic | 0.9581 (0.9614) | 0.9629 (0.9660) | 0.9591 (0.9629) | 0.9592 (0.9624) | ok |

## Every arm against plain bvh-index (reported, not gated)

Time ratio, with the upper end of its 95 % CI in brackets.

| mesh | role | category | pick | lib4 | lib8 | lib16 | A/A |
|---|---|---|---:|---:|---:|---:|---|
| bunny | gated | idea-80-mesh | 0.9826 (0.9868) | 0.9821 (0.9869) | 0.9808 (0.9849) | 0.9818 (0.9859) | ok |
| dragon_res4 | gated | idea-80-mesh | 0.9880 (0.9897) | 0.9880 (0.9902) | 0.9881 (0.9900) | 0.9881 (0.9899) | ok |
| dragon_res3 | gated | idea-80-mesh | 0.9959 (0.9990) | 0.9955 (0.9978) | 0.9968 (0.9995) | 0.9957 (0.9987) | ok |
| crytek_sponza | gated | idea-80-mesh | 0.9668 (0.9706) | 0.9668 (0.9706) | 0.9668 (0.9706) | 0.9668 (0.9706) | ok |
| high_depth_complexity | reported | test-mesh | 0.9443 (0.9537) | 0.9490 (0.9555) | 0.9573 (0.9659) | 0.9421 (0.9524) | ok |
| lowpoly_9750bf6006a340988972e718f2c262f7 | reported | lowpoly | 0.9822 (0.9875) | 0.9835 (0.9885) | 0.9832 (0.9884) | 0.9822 (0.9875) | ok |
| curved_torus | reported | test-mesh | 0.9985 (1.0002) | 1.0000 (1.0000) | 0.9985 (1.0002) | 0.9985 (1.0002) | ok |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | reported | lowpoly | 0.9982 (1.0022) | 0.9979 (1.0019) | 0.9980 (1.0020) | 0.9982 (1.0022) | ok |
| suzane_lvl_1 | reported | test-mesh | 0.9916 (0.9970) | 1.0024 (1.0061) | 0.9923 (0.9980) | 0.9932 (0.9988) | ok |
| thin_de99909c8ede482dbd0e081936c97247 | reported | thin | 0.9297 (0.9349) | 0.9398 (0.9496) | 0.9379 (0.9480) | 0.9297 (0.9349) | ok |
| lowpoly_c789ae2785584256873929f3fd2621a2 | reported | lowpoly | 0.9856 (0.9884) | 0.9875 (0.9907) | 0.9855 (0.9884) | 0.9856 (0.9884) | ok |
| clutter_1060361948a049489e30ecfd98d0fcb0 | reported | clutter | 0.9119 (0.9194) | 0.9157 (0.9223) | 0.9162 (0.9230) | 0.9122 (0.9195) | ok |
| uneven_detail_scene | reported | generated | 1.0000 (1.0000) | 1.0000 (1.0000) | 1.0000 (1.0000) | 1.0000 (1.0000) | FAILED |
| thin_718f759b61924936997ef0dc0ba0d7a2 | reported | thin | 0.9929 (0.9955) | 0.9936 (0.9965) | 0.9940 (0.9967) | 0.9933 (0.9957) | ok |
| architecture_d541383370f147bfbbd4930152b15c14 | reported | architecture | 0.9816 (0.9871) | 0.9811 (0.9867) | 0.9815 (0.9870) | 0.9816 (0.9871) | ok |
| interior_64566aa3646e4b5e87ec45e7e2775def | reported | interior | 0.9804 (0.9892) | 0.9805 (0.9892) | 0.9804 (0.9892) | 0.9804 (0.9892) | FAILED |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | reported | organic | 0.9945 (0.9981) | 0.9973 (0.9998) | 0.9926 (0.9964) | 0.9945 (0.9981) | ok |
| interior_e6113364a9ce4495876a15af3e021606 | reported | interior | 0.9671 (0.9699) | 0.9669 (0.9700) | 0.9671 (0.9699) | 0.9671 (0.9699) | ok |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | reported | clutter | 1.0003 (1.0025) | 1.0004 (1.0024) | 1.0004 (1.0024) | 1.0003 (1.0025) | ok |
| clutter_ddc4513b011945ca996952bd1ff3204a | reported | clutter | 0.9781 (0.9867) | 0.9843 (0.9934) | 0.9777 (0.9866) | 0.9808 (0.9878) | ok |
| organic_fa01dd548d3e4164bce483005d5c1f49 | reported | organic | 0.9790 (0.9841) | 0.9814 (0.9866) | 0.9815 (0.9868) | 0.9790 (0.9841) | ok |
| interior_8160094ef724462d80ad46660461f5d1 | reported | interior | 0.8839 (0.8916) | 0.8828 (0.8902) | 0.8828 (0.8896) | 0.8839 (0.8916) | ok |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | reported | architecture | 0.9968 (0.9991) | 0.9965 (0.9988) | 0.9965 (0.9989) | 0.9968 (0.9991) | FAILED |
| architecture_870f1367c3bd4f5fb2256513cd40402f | reported | architecture | 0.9775 (0.9811) | 0.9741 (0.9775) | 0.9773 (0.9805) | 0.9770 (0.9802) | ok |
| thin_5c833c5c09034a46b928f6fbef3f9999 | reported | thin | 0.9846 (0.9889) | 0.9901 (0.9945) | 0.9894 (0.9937) | 0.9853 (0.9897) | ok |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | reported | interior | 0.9180 (0.9319) | 0.9637 (0.9751) | 0.9352 (0.9490) | 0.9103 (0.9241) | ok |
| clutter_17364d5099134979b6e54df14195d851 | reported | clutter | 0.9725 (0.9749) | 0.9725 (0.9749) | 0.9725 (0.9749) | 0.9725 (0.9749) | ok |
| thin_84d49dc0a9214b17ad48eda985f80dea | reported | thin | 0.9994 (1.0021) | 0.9973 (1.0001) | 0.9986 (1.0014) | 0.9994 (1.0021) | ok |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | reported | architecture | 0.9595 (0.9629) | 0.9596 (0.9629) | 0.9595 (0.9629) | 0.9595 (0.9629) | ok |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | reported | organic | 0.9836 (0.9870) | 0.9886 (0.9921) | 0.9847 (0.9884) | 0.9848 (0.9881) | ok |

## Every arm against the full 153-tree pick (reported, not gated)

Time ratio, with the upper end of its 95 % CI in brackets.

| mesh | role | category | lib4 | lib8 | lib16 | A/A |
|---|---|---|---:|---:|---:|---|
| bunny | gated | idea-80-mesh | 0.9994 (1.0010) | 0.9982 (0.9992) | 0.9992 (0.9999) | ok |
| dragon_res4 | gated | idea-80-mesh | 1.0000 (1.0021) | 1.0001 (1.0008) | 1.0002 (1.0007) | ok |
| dragon_res3 | gated | idea-80-mesh | 0.9995 (1.0014) | 1.0009 (1.0023) | 0.9998 (1.0000) | ok |
| crytek_sponza | gated | idea-80-mesh | 1.0000 (1.0000) | 1.0000 (1.0000) | 1.0000 (1.0000) | ok |
| high_depth_complexity | reported | test-mesh | 1.0050 (1.0136) | 1.0138 (1.0174) | 0.9977 (0.9996) | ok |
| lowpoly_9750bf6006a340988972e718f2c262f7 | reported | lowpoly | 1.0013 (1.0034) | 1.0009 (1.0031) | 1.0000 (1.0000) | ok |
| curved_torus | reported | test-mesh | 1.0015 (1.0029) | 1.0000 (1.0000) | 1.0000 (1.0000) | ok |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | reported | lowpoly | 0.9997 (1.0000) | 0.9998 (1.0002) | 1.0000 (1.0000) | ok |
| suzane_lvl_1 | reported | test-mesh | 1.0109 (1.0150) | 1.0007 (1.0046) | 1.0016 (1.0037) | ok |
| thin_de99909c8ede482dbd0e081936c97247 | reported | thin | 1.0109 (1.0189) | 1.0088 (1.0171) | 1.0000 (1.0000) | ok |
| lowpoly_c789ae2785584256873929f3fd2621a2 | reported | lowpoly | 1.0019 (1.0030) | 0.9999 (1.0000) | 1.0000 (1.0000) | ok |
| clutter_1060361948a049489e30ecfd98d0fcb0 | reported | clutter | 1.0042 (1.0064) | 1.0047 (1.0068) | 1.0004 (1.0015) | ok |
| uneven_detail_scene | reported | generated | 1.0000 (1.0000) | 1.0000 (1.0000) | 1.0000 (1.0000) | FAILED |
| thin_718f759b61924936997ef0dc0ba0d7a2 | reported | thin | 1.0007 (1.0028) | 1.0011 (1.0033) | 1.0004 (1.0013) | ok |
| architecture_d541383370f147bfbbd4930152b15c14 | reported | architecture | 0.9995 (1.0005) | 0.9999 (1.0005) | 1.0000 (1.0000) | ok |
| interior_64566aa3646e4b5e87ec45e7e2775def | reported | interior | 1.0000 (1.0001) | 1.0000 (1.0000) | 1.0000 (1.0000) | FAILED |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | reported | organic | 1.0028 (1.0056) | 0.9981 (0.9997) | 1.0000 (1.0001) | ok |
| interior_e6113364a9ce4495876a15af3e021606 | reported | interior | 0.9998 (1.0008) | 1.0000 (1.0000) | 1.0000 (1.0000) | ok |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | reported | clutter | 1.0001 (1.0008) | 1.0001 (1.0008) | 1.0000 (1.0000) | ok |
| clutter_ddc4513b011945ca996952bd1ff3204a | reported | clutter | 1.0063 (1.0092) | 0.9996 (1.0017) | 1.0027 (1.0088) | ok |
| organic_fa01dd548d3e4164bce483005d5c1f49 | reported | organic | 1.0024 (1.0039) | 1.0026 (1.0040) | 1.0000 (1.0000) | ok |
| interior_8160094ef724462d80ad46660461f5d1 | reported | interior | 0.9987 (1.0011) | 0.9987 (1.0001) | 1.0000 (1.0000) | ok |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | reported | architecture | 0.9997 (1.0010) | 0.9997 (0.9999) | 1.0000 (1.0000) | FAILED |
| architecture_870f1367c3bd4f5fb2256513cd40402f | reported | architecture | 0.9966 (0.9989) | 0.9998 (1.0024) | 0.9995 (1.0020) | ok |
| thin_5c833c5c09034a46b928f6fbef3f9999 | reported | thin | 1.0056 (1.0083) | 1.0049 (1.0071) | 1.0006 (1.0018) | ok |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | reported | interior | 1.0498 (1.0623) | 1.0188 (1.0322) | 0.9916 (0.9993) | ok |
| clutter_17364d5099134979b6e54df14195d851 | reported | clutter | 1.0000 (1.0000) | 1.0000 (1.0000) | 1.0000 (1.0000) | ok |
| thin_84d49dc0a9214b17ad48eda985f80dea | reported | thin | 0.9979 (0.9997) | 0.9993 (1.0008) | 1.0000 (1.0002) | ok |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | reported | architecture | 1.0000 (1.0001) | 1.0000 (1.0000) | 1.0000 (1.0000) | ok |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | reported | organic | 1.0050 (1.0077) | 1.0011 (1.0024) | 1.0012 (1.0023) | ok |

A/A control failed on these reported meshes, so their rows say nothing: uneven_detail_scene, interior_64566aa3646e4b5e87ec45e7e2775def, architecture_c0fb4f8dfd284602971dce611ebf04ec.

## Counted cost of every arm against the default SAH (reported, not gated)

The tool's counted pass on the cap views, at the recorded 64 rays per side. Not time.

| mesh | pick | lib4 | lib8 | lib16 |
|---|---:|---:|---:|---:|
| bunny | 0.9743 | 0.9749 | 0.9728 | 0.9731 |
| dragon_res4 | 0.9672 | 0.9695 | 0.9679 | 0.9678 |
| dragon_res3 | 0.9761 | 0.9777 | 0.9767 | 0.9758 |
| crytek_sponza | 0.8452 | 0.8452 | 0.8452 | 0.8452 |
| high_depth_complexity | 0.9443 | 0.9443 | 0.9548 | 0.9408 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.9372 | 0.9383 | 0.9375 | 0.9372 |
| curved_torus | 0.9530 | 0.9547 | 0.9530 | 0.9530 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.9731 | 0.9732 | 0.9731 | 0.9731 |
| suzane_lvl_1 | 0.9439 | 0.9619 | 0.9437 | 0.9453 |
| thin_de99909c8ede482dbd0e081936c97247 | 0.8897 | 0.9053 | 0.9026 | 0.8897 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.9651 | 0.9676 | 0.9651 | 0.9651 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.8618 | 0.8674 | 0.8682 | 0.8621 |
| uneven_detail_scene | 0.9331 | 0.9331 | 0.9331 | 0.9331 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.9613 | 0.9622 | 0.9625 | 0.9621 |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.7818 | 0.7822 | 0.7821 | 0.7818 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.9403 | 0.9404 | 0.9403 | 0.9403 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 0.9415 | 0.9450 | 0.9406 | 0.9415 |
| interior_e6113364a9ce4495876a15af3e021606 | 0.9416 | 0.9425 | 0.9416 | 0.9416 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.9653 | 0.9651 | 0.9651 | 0.9653 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 0.7380 | 0.7397 | 0.7382 | 0.7383 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 0.9196 | 0.9213 | 0.9206 | 0.9196 |
| interior_8160094ef724462d80ad46660461f5d1 | 0.7809 | 0.7815 | 0.7796 | 0.7809 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0.9548 | 0.9542 | 0.9547 | 0.9548 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.8885 | 0.8887 | 0.8897 | 0.8896 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.9555 | 0.9665 | 0.9628 | 0.9569 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.8902 | 0.9395 | 0.9088 | 0.8797 |
| clutter_17364d5099134979b6e54df14195d851 | 0.8123 | 0.8123 | 0.8123 | 0.8123 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.9780 | 0.9783 | 0.9782 | 0.9781 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.1185 | 0.1185 | 0.1185 | 0.1185 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.9557 | 0.9616 | 0.9570 | 0.9565 |

## Median of `lib8` by scene type, reported meshes with a clean control (not gated)

| category | meshes | lib8/SAH | lib8/plain | lib8/full pick |
|---|---:|---:|---:|---:|
| architecture | 3 | 0.7786 | 0.9773 | 0.9999 |
| clutter | 4 | 0.8628 | 0.9751 | 1.0001 |
| interior | 3 | 0.9198 | 0.9352 | 1.0000 |
| lowpoly | 3 | 0.9784 | 0.9855 | 0.9999 |
| organic | 3 | 0.9482 | 0.9847 | 1.0011 |
| test-mesh | 3 | 0.9630 | 0.9923 | 1.0007 |
| thin | 4 | 0.9699 | 0.9917 | 1.0030 |

## Memory and library use (reported, not gated)

Every MB figure counts its joined trees plus plain bvh-index. `on plain` is the number of cap views on which the arm traced plain bvh-index: a rejected plane for the full pick, the fallback for the library.

| mesh | planes found | all usable trees MB | lib4 MB | lib8 MB | lib16 MB | trees used by pick | by lib8 | pick on plain | lib8 on plain |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 16 | 17.59 | 0.72 | 1.30 | 2.45 | 26 | 7 | 12 | 41 |
| dragon_res4 | 16 | 36.43 | 1.61 | 2.89 | 5.47 | 12 | 5 | 0 | 0 |
| dragon_res3 | 16 | 154.42 | 6.89 | 12.40 | 23.42 | 34 | 8 | 12 | 24 |
| crytek_sponza | 16 | 571.43 | 35.27 | 63.47 | 119.90 | 3 | 2 | 81 | 81 |
| high_depth_complexity | 16 | 0.84 | 0.03 | 0.06 | 0.11 | 4 | 3 | 0 | 0 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 16 | 2.00 | 0.08 | 0.15 | 0.28 | 9 | 5 | 0 | 3 |
| curved_torus | 16 | 2.73 | 0.10 | 0.18 | 0.34 | 2 | 2 | 104 | 104 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 16 | 5.35 | 0.25 | 0.45 | 0.86 | 6 | 7 | 7 | 9 |
| suzane_lvl_1 | 16 | 13.07 | 0.56 | 1.01 | 1.90 | 12 | 6 | 45 | 44 |
| thin_de99909c8ede482dbd0e081936c97247 | 16 | 6.40 | 0.27 | 0.50 | 0.94 | 6 | 8 | 0 | 0 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 16 | 7.39 | 0.29 | 0.53 | 1.00 | 13 | 6 | 54 | 69 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 16 | 11.15 | 0.42 | 0.76 | 1.43 | 13 | 7 | 0 | 7 |
| uneven_detail_scene | 3 | 6.71 | 0.67 | 0.67 | 0.67 | 1 | 1 | 216 | 216 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 16 | 20.79 | 0.86 | 1.55 | 2.92 | 15 | 7 | 46 | 58 |
| architecture_d541383370f147bfbbd4930152b15c14 | 16 | 32.66 | 1.57 | 2.82 | 5.33 | 5 | 3 | 77 | 77 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 16 | 27.25 | 1.66 | 3.00 | 5.65 | 4 | 4 | 103 | 103 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 16 | 39.31 | 1.72 | 3.09 | 5.85 | 13 | 9 | 65 | 57 |
| interior_e6113364a9ce4495876a15af3e021606 | 16 | 42.11 | 1.86 | 3.35 | 6.34 | 2 | 2 | 0 | 0 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 16 | 41.69 | 2.24 | 4.03 | 7.62 | 6 | 4 | 42 | 39 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 16 | 66.57 | 2.95 | 5.30 | 10.01 | 13 | 6 | 51 | 37 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 16 | 77.68 | 3.20 | 5.77 | 10.90 | 20 | 9 | 8 | 13 |
| interior_8160094ef724462d80ad46660461f5d1 | 16 | 53.27 | 3.41 | 6.14 | 11.61 | 8 | 5 | 0 | 0 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 16 | 97.46 | 4.12 | 7.42 | 14.03 | 16 | 6 | 85 | 97 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 16 | 91.22 | 4.51 | 8.12 | 15.35 | 21 | 7 | 3 | 9 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 16 | 146.63 | 6.32 | 11.38 | 21.49 | 29 | 8 | 2 | 12 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 16 | 127.09 | 6.22 | 11.21 | 21.17 | 12 | 7 | 0 | 3 |
| clutter_17364d5099134979b6e54df14195d851 | 16 | 199.31 | 6.88 | 12.39 | 23.42 | 3 | 3 | 0 | 0 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 16 | 265.96 | 10.47 | 18.85 | 35.59 | 18 | 8 | 5 | 16 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 16 | 161.49 | 12.24 | 22.02 | 41.59 | 6 | 6 | 0 | 0 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 16 | 269.03 | 12.22 | 21.99 | 41.57 | 37 | 9 | 5 | 12 |

## Per-frame budget of the gated library (reported, not gated)

Lookup: the C++ kNN pick per view, and on how many cap views it agrees with the Python pick. Swap: the pooled time of a pass right after another library tree minus a pass right after the same tree, per view of 64 x 64 rays. Payback: rays per frame at which the lookup plus one swap is repaid by the per-ray saving, taking the swap as a fixed cost.

| mesh | lookup ns/view | agrees | Python lookup ns/view | swap ns/view | after swap / after same | payback rays vs SAH | vs plain |
|---|---:|---:|---:|---:|---:|---:|---:|
| bunny | 3055 | 216 / 216 | 84250 | 4479 | 1.0080 | 2469 | 2606 |
| dragon_res4 | 4798 | 216 / 216 | 79400 | 6383 | 1.0120 | 3536 | 6842 |
| dragon_res3 | 5005 | 216 / 216 | 77146 | 7421 | 1.0112 | 5583 | 24397 |
| crytek_sponza | 3460 | 216 / 216 | 103429 | 12203 | 1.0119 | 304 | 2010 |

## Training cost of the greedy library (reported)

Pooled counted cost on training views of the best tree in the library per view, over plain bvh-index alone. Training views only; this is not a result.

| mesh | K=1 | K=2 | K=3 | K=4 | K=5 | K=6 | K=7 | K=8 | K=9 | K=10 | K=11 | K=12 | K=13 | K=14 | K=15 | K=16 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bunny | 0.9913 | 0.9877 | 0.9849 | 0.9837 | 0.9826 | 0.9820 | 0.9814 | 0.9809 | 0.9804 | 0.9801 | 0.9799 | 0.9796 | 0.9794 | 0.9793 | 0.9792 | 0.9791 |
| dragon_res4 | 0.9818 | 0.9770 | 0.9757 | 0.9743 | 0.9734 | 0.9726 | 0.9718 | 0.9714 | 0.9710 | 0.9707 | 0.9704 | 0.9702 | 0.9700 | 0.9699 | 0.9698 | 0.9697 |
| dragon_res3 | 0.9921 | 0.9902 | 0.9887 | 0.9876 | 0.9867 | 0.9858 | 0.9853 | 0.9849 | 0.9845 | 0.9841 | 0.9839 | 0.9836 | 0.9834 | 0.9832 | 0.9831 | 0.9830 |
| crytek_sponza | 0.9800 | 0.9692 | 0.9630 | 0.9582 | 0.9535 | 0.9530 | 0.9526 | 0.9522 | 0.9520 | 0.9520 | 0.9519 | 0.9519 | 0.9518 | 0.9518 | 0.9518 | 0.9518 |
| high_depth_complexity | 0.9573 | 0.9412 | 0.9376 | 0.9360 | 0.9353 | 0.9348 | 0.9344 | 0.9340 | 0.9338 | 0.9337 | 0.9337 | 0.9337 | 0.9337 | 0.9337 | 0.9337 | 0.9337 |
| lowpoly_9750bf6006a340988972e718f2c262f7 | 0.9896 | 0.9822 | 0.9780 | 0.9772 | 0.9768 | 0.9765 | 0.9762 | 0.9761 | 0.9759 | 0.9758 | 0.9758 | 0.9757 | 0.9756 | 0.9756 | 0.9756 | 0.9756 |
| curved_torus | 0.9932 | 0.9864 | 0.9821 | 0.9778 | 0.9768 | 0.9759 | 0.9754 | 0.9750 | 0.9746 | 0.9743 | 0.9740 | 0.9737 | 0.9734 | 0.9732 | 0.9730 | 0.9728 |
| lowpoly_08f98aacb6dd4fe2944db7d93624d12b | 0.9948 | 0.9915 | 0.9890 | 0.9888 | 0.9887 | 0.9886 | 0.9885 | 0.9885 | 0.9885 | 0.9884 | 0.9884 | 0.9884 | 0.9884 | 0.9884 | 0.9884 | 0.9884 |
| suzane_lvl_1 | 0.9913 | 0.9873 | 0.9843 | 0.9827 | 0.9813 | 0.9807 | 0.9803 | 0.9799 | 0.9795 | 0.9793 | 0.9792 | 0.9791 | 0.9790 | 0.9789 | 0.9788 | 0.9787 |
| thin_de99909c8ede482dbd0e081936c97247 | 0.9106 | 0.9035 | 0.9011 | 0.8992 | 0.8990 | 0.8989 | 0.8988 | 0.8987 | 0.8987 | 0.8987 | 0.8987 | 0.8987 | 0.8986 | 0.8986 | 0.8986 | 0.8986 |
| lowpoly_c789ae2785584256873929f3fd2621a2 | 0.9983 | 0.9975 | 0.9973 | 0.9972 | 0.9971 | 0.9971 | 0.9970 | 0.9970 | 0.9970 | 0.9970 | 0.9970 | 0.9970 | 0.9970 | 0.9970 | 0.9970 | 0.9970 |
| clutter_1060361948a049489e30ecfd98d0fcb0 | 0.9605 | 0.9466 | 0.9416 | 0.9373 | 0.9348 | 0.9324 | 0.9302 | 0.9297 | 0.9293 | 0.9290 | 0.9287 | 0.9285 | 0.9282 | 0.9280 | 0.9278 | 0.9277 |
| uneven_detail_scene | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 | 0.9889 |
| thin_718f759b61924936997ef0dc0ba0d7a2 | 0.9912 | 0.9902 | 0.9897 | 0.9895 | 0.9893 | 0.9892 | 0.9891 | 0.9890 | 0.9890 | 0.9889 | 0.9889 | 0.9888 | 0.9888 | 0.9888 | 0.9887 | 0.9887 |
| architecture_d541383370f147bfbbd4930152b15c14 | 0.9494 | 0.9364 | 0.9306 | 0.9298 | 0.9292 | 0.9288 | 0.9284 | 0.9282 | 0.9281 | 0.9280 | 0.9279 | 0.9279 | 0.9279 | 0.9279 | 0.9279 | 0.9278 |
| interior_64566aa3646e4b5e87ec45e7e2775def | 0.9679 | 0.9564 | 0.9505 | 0.9449 | 0.9439 | 0.9434 | 0.9429 | 0.9426 | 0.9424 | 0.9423 | 0.9422 | 0.9422 | 0.9422 | 0.9421 | 0.9421 | 0.9421 |
| organic_ce566539ee7c4e2dabe5767154a1cbfc | 0.9969 | 0.9948 | 0.9945 | 0.9942 | 0.9940 | 0.9939 | 0.9937 | 0.9937 | 0.9936 | 0.9936 | 0.9935 | 0.9935 | 0.9935 | 0.9935 | 0.9935 | 0.9935 |
| interior_e6113364a9ce4495876a15af3e021606 | 0.9543 | 0.9396 | 0.9337 | 0.9293 | 0.9276 | 0.9267 | 0.9264 | 0.9262 | 0.9261 | 0.9260 | 0.9260 | 0.9260 | 0.9260 | 0.9260 | 0.9260 | 0.9260 |
| clutter_cbc1a5745e7b4c2a959eae202d4e08a3 | 0.9905 | 0.9862 | 0.9834 | 0.9821 | 0.9810 | 0.9802 | 0.9796 | 0.9791 | 0.9787 | 0.9785 | 0.9784 | 0.9783 | 0.9782 | 0.9781 | 0.9780 | 0.9780 |
| clutter_ddc4513b011945ca996952bd1ff3204a | 0.9815 | 0.9751 | 0.9723 | 0.9701 | 0.9686 | 0.9674 | 0.9664 | 0.9659 | 0.9654 | 0.9650 | 0.9646 | 0.9643 | 0.9640 | 0.9637 | 0.9635 | 0.9633 |
| organic_fa01dd548d3e4164bce483005d5c1f49 | 0.9900 | 0.9880 | 0.9867 | 0.9858 | 0.9851 | 0.9845 | 0.9842 | 0.9840 | 0.9838 | 0.9837 | 0.9836 | 0.9836 | 0.9836 | 0.9836 | 0.9836 | 0.9836 |
| interior_8160094ef724462d80ad46660461f5d1 | 0.8806 | 0.8622 | 0.8503 | 0.8449 | 0.8402 | 0.8385 | 0.8372 | 0.8365 | 0.8360 | 0.8356 | 0.8354 | 0.8353 | 0.8352 | 0.8351 | 0.8351 | 0.8351 |
| architecture_c0fb4f8dfd284602971dce611ebf04ec | 0.9943 | 0.9911 | 0.9898 | 0.9889 | 0.9882 | 0.9878 | 0.9875 | 0.9873 | 0.9872 | 0.9871 | 0.9871 | 0.9870 | 0.9870 | 0.9870 | 0.9870 | 0.9870 |
| architecture_870f1367c3bd4f5fb2256513cd40402f | 0.9631 | 0.9504 | 0.9474 | 0.9455 | 0.9448 | 0.9442 | 0.9439 | 0.9436 | 0.9433 | 0.9431 | 0.9430 | 0.9429 | 0.9428 | 0.9428 | 0.9428 | 0.9427 |
| thin_5c833c5c09034a46b928f6fbef3f9999 | 0.9781 | 0.9737 | 0.9721 | 0.9712 | 0.9704 | 0.9701 | 0.9698 | 0.9696 | 0.9693 | 0.9692 | 0.9690 | 0.9689 | 0.9688 | 0.9687 | 0.9686 | 0.9686 |
| interior_3791a3b9092f42de8fd2cd197fa8d34c | 0.9591 | 0.9421 | 0.9318 | 0.9216 | 0.9181 | 0.9158 | 0.9141 | 0.9126 | 0.9112 | 0.9099 | 0.9090 | 0.9083 | 0.9076 | 0.9071 | 0.9065 | 0.9060 |
| clutter_17364d5099134979b6e54df14195d851 | 0.9681 | 0.9637 | 0.9635 | 0.9633 | 0.9633 | 0.9633 | 0.9633 | 0.9633 | 0.9633 | 0.9632 | 0.9632 | 0.9632 | 0.9632 | 0.9632 | 0.9632 | 0.9632 |
| thin_84d49dc0a9214b17ad48eda985f80dea | 0.9974 | 0.9959 | 0.9946 | 0.9941 | 0.9937 | 0.9933 | 0.9930 | 0.9928 | 0.9926 | 0.9925 | 0.9924 | 0.9923 | 0.9922 | 0.9922 | 0.9921 | 0.9920 |
| architecture_db92d31d66a24188a6ce2edf806f36a8 | 0.9050 | 0.8787 | 0.8744 | 0.8734 | 0.8726 | 0.8718 | 0.8717 | 0.8716 | 0.8715 | 0.8714 | 0.8714 | 0.8714 | 0.8714 | 0.8714 | 0.8714 | 0.8714 |
| organic_cefd12d475764ecd9b21c6abdb77d7eb | 0.9675 | 0.9637 | 0.9615 | 0.9595 | 0.9583 | 0.9574 | 0.9568 | 0.9564 | 0.9563 | 0.9562 | 0.9561 | 0.9560 | 0.9560 | 0.9559 | 0.9559 | 0.9558 |

## What this does not say

- Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.
- The library is chosen per mesh and does not transfer between meshes.
- The reported meshes are a selected set: those where counted cost predicted a gain for the full pick.
- The swap cost is a cache effect on one machine, measured at one ray density.
- Quick runs time the bunny only, with 5 rounds, and are never a verdict.
