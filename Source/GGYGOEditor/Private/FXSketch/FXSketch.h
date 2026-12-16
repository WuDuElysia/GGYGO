/** @file FXSketch.h @brief 编辑器内的动作特效草绘窗口。 */
#pragma once

namespace GGYGO::FXSketch
{
	/** 由编辑器模块注册工具菜单，打开页签时创建独立预览场景。 */
	void RegisterTab();
	/** 随模块退役页签，禁止新的预览实例。 */
	void UnregisterTab();
}
