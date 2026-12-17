// QEMU-only UEFI test. No writes to firmware variables or physical disks.
#include <efi.h>
#include <efilib.h>

static void report(const char *s)
{
    for (;*s;s++) __asm__ volatile("outb %0,$0xe9" : : "a"(*s));
}

static void finish(const char *message)
{
    report(message);
    __asm__ volatile("outl %0,$0xf4" : : "a"(0x10));
    for (;;) __asm__ volatile("hlt");
}

static void check_flag(CHAR16 *name, UINT8 expected)
{
    EFI_GUID global=EFI_GLOBAL_VARIABLE;
    UINT8 flag=255;
    UINTN size=1;
    EFI_STATUS result=uefi_call_wrapper(RT->GetVariable,5,name,&global,NULL,&size,&flag);
    if (EFI_ERROR(result) || size!=1 || flag!=expected) finish("Incorrect SecureBoot or SetupMode\n");
}

static void verify(EFI_HANDLE parent, EFI_HANDLE device, CHAR16 *name, BOOLEAN trusted)
{
    EFI_DEVICE_PATH *path=FileDevicePath(device,name);
    EFI_HANDLE image=NULL;
    if (!path) finish("Missing device path\n");
    EFI_STATUS result=uefi_call_wrapper(BS->LoadImage,6,FALSE,parent,path,NULL,0,&image);
    if (trusted) {
        if (result!=EFI_SUCCESS) finish("Signed child rejected\n");
        uefi_call_wrapper(BS->UnloadImage,1,image);
    } else if (result!=EFI_SECURITY_VIOLATION && result!=EFI_ACCESS_DENIED) {
        finish("Missing explicit rejection\n");
    }
    FreePool(path);
}

EFI_STATUS efi_main(EFI_HANDLE parent, EFI_SYSTEM_TABLE *table)
{
    InitializeLib(parent,table);
    report("Bypasser OVMF probe\n");
    check_flag(L"SecureBoot",1);
    check_flag(L"SetupMode",0);
    EFI_LOADED_IMAGE *self=NULL;
    EFI_GUID protocol=LOADED_IMAGE_PROTOCOL;
    if (EFI_ERROR(uefi_call_wrapper(BS->HandleProtocol,3,parent,&protocol,(void **)&self)))
        finish("Missing loaded image protocol\n");
    verify(parent,self->DeviceHandle,L"\\good.efi",TRUE);
    report("Signed accepted\n");
    verify(parent,self->DeviceHandle,L"\\plain.efi",FALSE);
    report("Unsigned denied\n");
    verify(parent,self->DeviceHandle,L"\\bad.efi",FALSE);
    finish("Tampered denied\n");
    return EFI_SUCCESS;
}
