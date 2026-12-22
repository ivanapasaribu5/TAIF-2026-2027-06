<div class="data-container">
  <div class="row">
    @foreach ($data as $item)
    <div class="col-sm-5 col-md-4 col-lg-4 col-xl-3" style="margin-bottom: 20px">
      <a class="ibox data-item" data-id="{{ $item->id }}">
        <div class="ibox-content no-padding border-left-right gallery-img">
          <div class="gallery-img-container">
          <img src="{{ asset('storage/' . $item->thumbnail_url) }}" alt="" class="img-fluid d-block mx-auto">
          </div>
        </div>
        <div class="ibox-content">
          <h5>{{ $item->type->type }}</h5>
          <h4>{{ $item->name }}</h4>
        </div>
      </a>
      <div class="context-wrapper">
        
      </div>
    </div>
    @endforeach
  </div>
  <div class="d-flex justify-content-center">
    {!! $data->links() !!}
  </div>
  <div class="modal inmodal fade" id="delete-modal" tabindex="-1" role="dialog" style="display: none;" aria-hidden="true">
    <div class="modal-dialog modal-md">
      <div class="modal-content">
        <div class="modal-header">
          <button type="button" class="close" data-dismiss="modal">
            <span aria-hidden="true">×</span>
            <span class="sr-only">Close</span>
          </button>
          <h4 style="font-size: 20px">Hapus {{$page ?? ''}} ?</h4>
        </div>
        <div class="modal-body">
          <p style="font-size: 16px">
            Apakah anda yakin untuk menghapus {{$page ?? ''}}? {{$page ?? ''}} yang dihapus tidak bisa dikembalikan.
          </p>
        </div>
        <div class="modal-footer">
          <button type="button" class="btn btn-white" data-dismiss="modal">Batal</button>
          <form action="" method="post" id="delete-form">
            @csrf
            @method('delete')
            <button type="submit" class="btn btn-danger">Hapus</button>
          </form>
        </div>
      </div>
    </div>
  </div>
</div>