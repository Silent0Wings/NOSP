	.file	"asm_check.cpp"
	.text
	.p2align 4
	.globl	_Z8hot_pathy
	.def	_Z8hot_pathy;	.scl	2;	.type	32;	.endef
	.seh_proc	_Z8hot_pathy
_Z8hot_pathy:
.LFB24:
	pushq	%rbx
	.seh_pushreg	%rbx
	subq	$48, %rsp
	.seh_stackalloc	48
	.seh_endprologue
	movl	$1, %edx
	movq	%rcx, %rbx
	leaq	_ZZ8hot_pathyE24__tracy_source_location8(%rip), %rcx
.LEHB0:
	call	___tracy_emit_zone_begin
.LEHE0:
	xorl	%r8d, %r8d
	movq	%rbx, %rdx
	xorl	%ecx, %ecx
	movq	%rax, 40(%rsp)
.LEHB1:
	call	___tracy_emit_memory_alloc
	xorl	%edx, %edx
	xorl	%ecx, %ecx
	call	___tracy_emit_memory_free
.LEHE1:
	movq	40(%rsp), %rcx
	call	___tracy_emit_zone_end
	movq	%rbx, %rax
	addq	$48, %rsp
	popq	%rbx
	ret
.L3:
	movq	40(%rsp), %rcx
	movq	%rax, %rbx
	call	___tracy_emit_zone_end
	movq	%rbx, %rcx
.LEHB2:
	call	_Unwind_Resume
	nop
.LEHE2:
	.seh_handler	__gxx_personality_seh0, @unwind, @except
	.seh_handlerdata
.LLSDA24:
	.byte	0xff
	.byte	0xff
	.byte	0x1
	.uleb128 .LLSDACSE24-.LLSDACSB24
.LLSDACSB24:
	.uleb128 .LEHB0-.LFB24
	.uleb128 .LEHE0-.LEHB0
	.uleb128 0
	.uleb128 0
	.uleb128 .LEHB1-.LFB24
	.uleb128 .LEHE1-.LEHB1
	.uleb128 .L3-.LFB24
	.uleb128 0
	.uleb128 .LEHB2-.LFB24
	.uleb128 .LEHE2-.LEHB2
	.uleb128 0
	.uleb128 0
.LLSDACSE24:
	.text
	.seh_endproc
	.section .rdata,"dr"
.LC0:
	.ascii "hot_path\0"
	.align 8
.LC1:
	.ascii ".dsh/profiling_test/asm_check.cpp\0"
	.align 32
_ZZ8hot_pathyE24__tracy_source_location8:
	.quad	.LC0
	.quad	.LC0
	.quad	.LC1
	.long	8
	.long	0
	.def	__gxx_personality_seh0;	.scl	2;	.type	32;	.endef
	.ident	"GCC: (Rev6, Built by MSYS2 project) 16.1.0"
	.def	___tracy_emit_zone_begin;	.scl	2;	.type	32;	.endef
	.def	___tracy_emit_memory_alloc;	.scl	2;	.type	32;	.endef
	.def	___tracy_emit_memory_free;	.scl	2;	.type	32;	.endef
	.def	___tracy_emit_zone_end;	.scl	2;	.type	32;	.endef
	.def	_Unwind_Resume;	.scl	2;	.type	32;	.endef
